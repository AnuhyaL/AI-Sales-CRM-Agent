"""AI Sales Assistant: a tool-calling agent over authorized CRM queries.

- Read-only tools (search leads, follow-ups, summaries, analytics, knowledge base) run directly.
- Drafting an email creates a draft in `pending_approval`; nothing is sent from chat.
- State-changing actions (status updates) are *proposed* and return a one-time confirmation token;
  they only execute after the user confirms via /api/assistant/confirm.
- Without an LLM, a deterministic intent router maps common questions to the same tools.
"""
import json
import logging
import re
import secrets
import time
from collections import Counter
from datetime import date, timedelta
from threading import Lock

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import LEAD_STATUSES, EmailDraft, FollowUpTask, Lead, User
from app.services.emails import generate_email
from app.services.extraction import CITIES
from app.services.leads import log_interaction
from app.services.llm import get_llm, is_anthropic, llm_available
from app.services.rag import answer_question

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5
ACTION_TTL_SECONDS = 600


# ---------------- Pending (confirm-before-execute) actions ----------------
class PendingActions:
    def __init__(self):
        self._items: dict[str, dict] = {}
        self._lock = Lock()

    def create(self, user_id: int, action: dict) -> str:
        token = secrets.token_urlsafe(16)
        with self._lock:
            now = time.time()
            self._items = {k: v for k, v in self._items.items() if v["expires"] > now}
            self._items[token] = {"user_id": user_id, "action": action, "expires": now + ACTION_TTL_SECONDS}
        return token

    def pop(self, token: str, user_id: int) -> dict | None:
        with self._lock:
            item = self._items.pop(token, None)
        if not item or item["user_id"] != user_id or item["expires"] < time.time():
            return None
        return item["action"]


pending_actions = PendingActions()


def lead_row(lead: Lead) -> dict:
    return {"id": lead.id, "name": lead.name, "company": lead.company, "location": lead.location,
            "service": lead.service_category, "budget": lead.budget, "score": lead.score,
            "category": lead.category, "status": lead.status, "source": lead.source}


class CRMTools:
    """Tool implementations bound to the current DB session and user (authorization context)."""

    def __init__(self, db: Session, user: User, context_lead_id: int | None = None):
        self.db, self.user, self.context_lead_id = db, user, context_lead_id
        self.data: dict | None = None
        self.pending_action: dict | None = None

    # ---- read tools ----
    def search_leads(self, category: str | None = None, status: str | None = None, location: str | None = None,
                     source: str | None = None, service: str | None = None, min_score: int | None = None,
                     sort_by: str = "score", limit: int = 10) -> str:
        stmt = select(Lead)
        if category:
            stmt = stmt.where(func.lower(Lead.category) == category.lower())
        if status:
            stmt = stmt.where(func.lower(Lead.status) == status.lower())
        if location:
            stmt = stmt.where(Lead.location.ilike(f"%{location}%"))
        if source:
            stmt = stmt.where(Lead.source.ilike(f"%{source}%"))
        if service:
            stmt = stmt.where(Lead.service_category.ilike(f"%{service}%"))
        if min_score is not None:
            stmt = stmt.where(Lead.score >= min_score)
        order = {"score": Lead.score.desc(), "budget": Lead.budget.desc(), "recent": Lead.created_at.desc()}
        stmt = stmt.order_by(order.get(sort_by, Lead.score.desc()).nulls_last()).limit(max(1, min(limit, 50)))
        rows = [lead_row(l) for l in self.db.scalars(stmt)]
        self.data = {"type": "leads", "rows": rows}
        return json.dumps({"count": len(rows), "leads": rows}, default=str)

    def get_follow_ups(self, when: str = "upcoming") -> str:
        today = date.today()
        stmt = select(FollowUpTask).where(FollowUpTask.status == "pending")
        if when == "today":
            stmt = stmt.where(FollowUpTask.due_date == today)
        elif when == "tomorrow":
            stmt = stmt.where(FollowUpTask.due_date == today + timedelta(days=1))
        elif when == "overdue":
            stmt = stmt.where(FollowUpTask.due_date < today)
        elif when == "this_week":
            stmt = stmt.where(FollowUpTask.due_date.between(today, today + timedelta(days=7)))
        rows = [{"task_id": t.id, "lead_id": t.lead_id, "lead": t.lead.name, "category": t.lead.category,
                 "title": t.title, "type": t.type, "due_date": t.due_date.isoformat(),
                 "overdue": t.due_date < today} for t in self.db.scalars(stmt.order_by(FollowUpTask.due_date).limit(30))]
        self.data = {"type": "follow_ups", "rows": rows}
        return json.dumps({"when": when, "count": len(rows), "follow_ups": rows})

    def _find_lead(self, lead_id: int | None = None, name: str | None = None) -> Lead | None:
        if lead_id:
            return self.db.get(Lead, lead_id)
        if name:
            return self.db.scalar(select(Lead).where(Lead.name.ilike(f"%{name}%")).order_by(Lead.created_at.desc()))
        if self.context_lead_id:
            return self.db.get(Lead, self.context_lead_id)
        return None

    def get_lead_details(self, lead_id: int | None = None, name: str | None = None) -> str:
        lead = self._find_lead(lead_id, name)
        if not lead:
            return json.dumps({"error": "Lead not found. Provide a lead id or name."})
        recent = [{"type": i.type, "summary": i.summary, "at": i.created_at.isoformat()} for i in lead.interactions[:5]]
        info = {**lead_row(lead), "email": lead.email, "phone": lead.phone, "requirement": lead.requirement,
                "message": lead.message, "intent": lead.intent, "urgency": lead.urgency, "sentiment": lead.sentiment,
                "missing_info": lead.missing_info, "ai_summary": lead.ai_summary, "recent_interactions": recent}
        self.data = {"type": "lead", "lead": lead_row(lead)}
        return json.dumps(info, default=str)

    def common_requirements(self, limit: int = 5) -> str:
        rows = self.db.execute(
            select(Lead.service_category, func.count(Lead.id)).where(Lead.service_category.is_not(None))
            .group_by(Lead.service_category).order_by(func.count(Lead.id).desc()).limit(limit)).all()
        words = Counter()
        for (req,) in self.db.execute(select(Lead.requirement).where(Lead.requirement.is_not(None)).limit(500)):
            words.update(w for w in re.findall(r"[a-z]{4,}", req.lower()) if w not in _STOP)
        result = {"by_service": [{"service": s, "count": c} for s, c in rows],
                  "top_keywords": [w for w, _ in words.most_common(8)]}
        self.data = {"type": "requirements", "rows": result["by_service"]}
        return json.dumps(result)

    def pipeline_summary(self) -> str:
        by_status = dict(self.db.execute(select(Lead.status, func.count(Lead.id)).group_by(Lead.status)).all())
        by_cat = dict(self.db.execute(select(Lead.category, func.count(Lead.id)).group_by(Lead.category)).all())
        value = self.db.scalar(select(func.coalesce(func.sum(Lead.budget), 0))
                               .where(Lead.status.not_in(["Converted", "Lost"]))) or 0
        result = {"by_status": by_status, "by_category": {str(k): v for k, v in by_cat.items()},
                  "open_pipeline_value": value, "total_leads": sum(by_status.values())}
        self.data = {"type": "summary", "summary": result}
        return json.dumps(result, default=str)

    def search_knowledge_base(self, question: str) -> str:
        res = answer_question(self.db, question)
        self.data = {"type": "knowledge", "sources": res["sources"]}
        return json.dumps({"answer": res["answer"], "found": res["found"],
                           "sources": [s["filename"] for s in res["sources"]]})

    # ---- write tools (gated) ----
    def draft_followup_email(self, lead_id: int | None = None, name: str | None = None,
                             purpose: str = "follow_up", instructions: str | None = None) -> str:
        lead = self._find_lead(lead_id, name)
        if not lead:
            return json.dumps({"error": "Lead not found."})
        if purpose not in ("follow_up", "info_request", "proposal"):
            purpose = "follow_up"
        email, by = generate_email(self.db, lead, purpose, self.user.full_name, instructions)
        draft = EmailDraft(lead_id=lead.id, created_by_id=self.user.id, subject=email.subject, body=email.body,
                           purpose=purpose, status="pending_approval", generated_by=by)
        self.db.add(draft)
        log_interaction(self.db, lead.id, "system", "Follow-up email drafted by AI assistant (pending approval)", self.user.id)
        self.db.commit()
        self.data = {"type": "email_draft", "draft": {"id": draft.id, "lead_id": lead.id, "lead": lead.name,
                                                       "subject": draft.subject, "body": draft.body}}
        return json.dumps({"draft_id": draft.id, "subject": draft.subject, "body": draft.body,
                           "note": "Draft saved with status pending_approval. It will NOT be sent until a salesperson approves it in Email Automation."})

    def propose_status_update(self, lead_id: int, new_status: str) -> str:
        lead = self.db.get(Lead, lead_id)
        if not lead:
            return json.dumps({"error": "Lead not found."})
        match = next((s for s in LEAD_STATUSES if s.lower() == new_status.lower()), None)
        if not match:
            return json.dumps({"error": f"Invalid status. Use one of: {', '.join(LEAD_STATUSES)}"})
        if self.user.role == "sales" and lead.owner_id not in (None, self.user.id):
            return json.dumps({"error": "Access denied: sales reps can only update their own or unassigned leads."})
        action = {"type": "update_status", "lead_id": lead.id, "lead_name": lead.name,
                  "from": lead.status, "to": match}
        token = pending_actions.create(self.user.id, action)
        self.pending_action = {**action, "token": token,
                               "description": f"Change status of {lead.name} from {lead.status} to {match}"}
        return json.dumps({"requires_confirmation": True, "description": self.pending_action["description"]})

    def as_langchain_tools(self) -> list[StructuredTool]:
        specs = [
            (self.search_leads, "search_leads",
             "Search/filter CRM leads. category: Hot|Warm|Cold. status: New|Contacted|Qualified|Proposal Sent|Negotiation|Converted|Lost. "
             "location: city. sort_by: score|budget|recent."),
            (self.get_follow_ups, "get_follow_ups", "List pending follow-up tasks. when: today|tomorrow|overdue|this_week|upcoming."),
            (self.get_lead_details, "get_lead_details", "Get full details of one lead by id or name (use to summarize a customer)."),
            (self.common_requirements, "common_requirements", "Most common customer requirements / requested services."),
            (self.pipeline_summary, "pipeline_summary", "Counts by status and category and open pipeline value."),
            (self.search_knowledge_base, "search_knowledge_base", "Answer questions about company products, pricing, policies from uploaded documents."),
            (self.draft_followup_email, "draft_followup_email",
             "Draft a personalised follow-up email for a lead (saved for approval, never sent). purpose: follow_up|info_request|proposal."),
            (self.propose_status_update, "propose_status_update",
             "Propose changing a lead's status. Requires the user's explicit confirmation before it is applied."),
        ]
        return [StructuredTool.from_function(func=f, name=n, description=d) for f, n, d in specs]


_STOP = {"need", "want", "with", "that", "this", "from", "have", "looking", "would", "like", "their", "they", "your",
         "build", "help", "also", "into", "about", "some", "more", "will", "should", "could", "company", "business"}

SYSTEM_PROMPT = (
    "You are an AI sales assistant inside a CRM. Use the provided tools to answer questions with real CRM data; "
    "never invent leads, numbers or customer details. Today's date is {today}. "
    "{context}"
    "Keep answers concise and well formatted (short bullet lists). "
    "You cannot send emails or delete records; drafted emails await salesperson approval. "
    "Status changes must go through propose_status_update and require user confirmation."
)


def execute_confirmed_action(db: Session, user: User, token: str) -> dict:
    action = pending_actions.pop(token, user.id)
    if not action:
        return {"ok": False, "message": "This action has expired or is invalid. Please ask again."}
    if action["type"] == "update_status":
        lead = db.get(Lead, action["lead_id"])
        if not lead:
            return {"ok": False, "message": "Lead no longer exists."}
        old = lead.status
        lead.status = action["to"]
        log_interaction(db, lead.id, "status_change", f"Status changed from {old} to {lead.status} (via AI assistant)", user.id)
        db.commit()
        return {"ok": True, "message": f"{lead.name} is now '{lead.status}'."}
    return {"ok": False, "message": "Unknown action."}


# ---------------- LLM agent ----------------
def run_llm_agent(tools: CRMTools, history: list[dict], message: str) -> str:
    llm = get_llm()
    lc_tools = tools.as_langchain_tools()
    by_name = {t.name: t for t in lc_tools}
    model = llm.bind_tools(lc_tools)
    context = f"The user is currently viewing lead id {tools.context_lead_id}. " if tools.context_lead_id else ""
    msgs = [SystemMessage(SYSTEM_PROMPT.format(today=date.today().isoformat(), context=context))]
    for h in history[-8:]:
        msgs.append(HumanMessage(h["content"]) if h["role"] == "user" else AIMessage(h["content"]))
    msgs.append(HumanMessage(message))
    for _ in range(MAX_TOOL_ROUNDS):
        ai: AIMessage = model.invoke(msgs)
        msgs.append(ai)
        if not ai.tool_calls:
            return ai.content
        for call in ai.tool_calls:
            tool = by_name.get(call["name"])
            try:
                out = tool.invoke(call["args"]) if tool else json.dumps({"error": "unknown tool"})
            except Exception as exc:
                out = json.dumps({"error": str(exc)})
            msgs.append(ToolMessage(content=str(out), tool_call_id=call["id"]))
    return "I couldn't complete that request within the allowed number of steps. Please try rephrasing."


def run_claude_agent(tools: CRMTools, history: list[dict], message: str) -> str:
    """Same agent on Claude via the Anthropic SDK's tool-use loop."""
    from app.services import claude
    lc_tools = {t.name: t for t in tools.as_langchain_tools()}
    tool_defs = [{"name": t.name, "description": t.description, "input_schema": t.args_schema.model_json_schema()}
                 for t in lc_tools.values()]
    context = f"The user is currently viewing lead id {tools.context_lead_id}. " if tools.context_lead_id else ""
    messages = [{"role": h["role"], "content": h["content"]} for h in history[-8:]]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    messages.append({"role": "user", "content": message})

    def execute(name: str, args: dict) -> str:
        tool = lc_tools.get(name)
        return str(tool.invoke(args)) if tool else json.dumps({"error": f"unknown tool {name}"})

    return claude.run_tool_loop(SYSTEM_PROMPT.format(today=date.today().isoformat(), context=context),
                                messages, tool_defs, execute, MAX_TOOL_ROUNDS)


# ---------------- Deterministic fallback ----------------
def _fmt_money(v) -> str:
    return f"${v:,.0f}" if v else "—"


def _fmt_leads(rows: list[dict], title: str) -> str:
    if not rows:
        return f"{title}: no matching leads found."
    top = ", ".join(f"**{r['name']}** ({r['score'] if r['score'] is not None else '—'})" for r in rows[:3])
    value = sum(r["budget"] or 0 for r in rows)
    return (f"{title}: found {len(rows)}. Top: {top}.\n"
            f"Combined stated budget: {_fmt_money(value)}. Full list in the table below.")


def run_fallback(tools: CRMTools, message: str) -> str:
    text = message.lower()
    category = next((c for c in ("hot", "warm", "cold") if re.search(rf"\b{c}\b", text)), None)
    status = next((s for s in LEAD_STATUSES if s.lower() in text), None)
    location = next((c for c in CITIES if re.search(rf"\b{c.lower()}\b", text)), None)
    id_match = re.search(r"(?:lead\s*#?|#)(\d+)", text)
    lead_id = int(id_match.group(1)) if id_match else None

    if re.search(r"follow[- ]?ups?|remind|due|overdue", text) and not re.search(r"email|draft|write", text):
        when = "overdue" if "overdue" in text else "tomorrow" if "tomorrow" in text else "today" if "today" in text \
            else "this_week" if "week" in text else "upcoming"
        data = json.loads(tools.get_follow_ups(when))
        if not data["follow_ups"]:
            return f"No pending follow-ups {when.replace('_', ' ')}."
        lines = [f"- {f['due_date']}: **{f['lead']}** — {f['title']} ({f['type']}){' ⚠️ overdue' if f['overdue'] else ''}"
                 for f in data["follow_ups"]]
        return f"Follow-ups {when.replace('_', ' ')} ({len(lines)}):\n" + "\n".join(lines)

    if re.search(r"email|draft|write", text):
        lead = tools._find_lead(lead_id, None) or _lead_by_name_in_text(tools, text)
        if not lead:
            return "Which lead should I draft the email for? Mention the lead id (e.g. 'lead #12') or open the lead first."
        purpose = "proposal" if "proposal" in text else "info_request" if re.search(r"missing|info|details", text) else "follow_up"
        data = json.loads(tools.draft_followup_email(lead.id, None, purpose))
        return (f"Draft created for **{lead.name}** (pending your approval in Email Automation):\n\n"
                f"**Subject:** {data['subject']}\n\n{data['body']}")

    if re.search(r"(change|update|set|move|mark).*(status|as|to)", text) and lead_id:
        target = next((s for s in LEAD_STATUSES if s.lower() in text), None)
        if target:
            data = json.loads(tools.propose_status_update(lead_id, target))
            return data.get("description", data.get("error", "")) + (" — please confirm." if data.get("requires_confirmation") else "")

    if re.search(r"summar|details|tell me about|who is", text):
        lead = tools._find_lead(lead_id, None) or _lead_by_name_in_text(tools, text)
        if not lead:
            return "Which customer? Mention a lead id (e.g. 'lead #12') or open a lead and ask again."
        d = json.loads(tools.get_lead_details(lead.id))
        missing = ", ".join(d["missing_info"] or []) or "none"
        return (f"**{d['name']}**{' (' + d['company'] + ')' if d['company'] else ''} — {d['category'] or 'Unscored'} lead, "
                f"score {d['score']}, status {d['status']}.\n"
                f"- Requirement: {d['requirement'] or 'not specified'}\n- Service: {d['service'] or 'n/a'}\n"
                f"- Budget: {_fmt_money(d['budget'])} · Location: {d['location'] or 'n/a'}\n"
                f"- Intent: {d['intent']} · Urgency: {d['urgency']} · Sentiment: {d['sentiment']}\n"
                f"- Missing info: {missing}")

    if re.search(r"common|popular|most requested|requirements", text):
        d = json.loads(tools.common_requirements())
        lines = [f"- {r['service']}: {r['count']} leads" for r in d["by_service"]]
        return "Most common customer requirements:\n" + "\n".join(lines) + \
            (f"\n\nFrequent keywords: {', '.join(d['top_keywords'])}" if d["top_keywords"] else "")

    if re.search(r"pipeline|how many|summary|overview|stats", text) and not (category or status or location):
        d = json.loads(tools.pipeline_summary())
        st = ", ".join(f"{k}: {v}" for k, v in d["by_status"].items())
        return (f"Pipeline overview — {d['total_leads']} leads, open pipeline value {_fmt_money(d['open_pipeline_value'])}.\n"
                f"- By status: {st}\n- By category: " + ", ".join(f"{k}: {v}" for k, v in d["by_category"].items()))

    if re.search(r"lead|customer|prospect|highest|top|best", text) or category or status or location:
        sort = "budget" if "budget" in text else "recent" if re.search(r"recent|latest|new\b", text) else "score"
        limit = int(m.group(1)) if (m := re.search(r"top\s+(\d+)", text)) else 10
        data = json.loads(tools.search_leads(category=category, status=status, location=location, sort_by=sort, limit=limit))
        title = " ".join(filter(None, [category and category.title(), status, "leads", location and f"from {location}"]))
        if sort == "score" and not (category or status or location):
            title = "Highest-scoring leads"
        return _fmt_leads(data["leads"], title[:1].upper() + title[1:])

    d = json.loads(tools.search_knowledge_base(message))
    return d["answer"]


def _lead_by_name_in_text(tools: CRMTools, text: str) -> Lead | None:
    names = tools.db.execute(select(Lead.id, Lead.name)).all()
    for lid, name in sorted(names, key=lambda r: -len(r[1])):
        first = name.lower().split()[0]
        if name.lower() in text or (len(first) > 3 and re.search(rf"\b{re.escape(first)}\b", text)):
            return tools.db.get(Lead, lid)
    return None


def chat(db: Session, user: User, message: str, history: list[dict], context_lead_id: int | None = None) -> dict:
    tools = CRMTools(db, user, context_lead_id)
    method = "fallback"
    reply = None
    if llm_available():
        try:
            reply = run_claude_agent(tools, history, message) if is_anthropic() else run_llm_agent(tools, history, message)
            method = "llm"
        except Exception:
            logger.exception("LLM assistant failed; using fallback router")
            tools.data, tools.pending_action = None, None
    if reply is None:
        reply = run_fallback(tools, message)
    return {"reply": reply, "data": tools.data, "pending_action": tools.pending_action, "method": method}
