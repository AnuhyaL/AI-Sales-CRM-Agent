"""LangGraph lead-processing agent.

    lead_input ──(invalid)──────────────────────────────────────────────┐
        │                                                               │
    extract_information ──(error)───────────────────────────────────────┤
        │                                                               │
    qualify_lead ──(too little info to score)──┐                        │
        │                                      │                        │
    score_lead                                 │                        │
        │                                      ▼                        │
        └──────────────────────────────► crm_update ──(duplicate/error)─┤
                                               │                        │
                                     generate_followup                  │
                                               │                        │
                              (email draft needs sign-off)              │
                                               │                        │
                                       human_approval                   │
                                               │                        ▼
                                               └──────────────────► final_response

Each node is wrapped so failures are captured in state and logged to agent_execution_logs;
routing then sends the run to final_response instead of crashing. Human approval is durable:
the run ends with the email draft in `pending_approval`, and a salesperson approves/sends it
later via the Email Automation API.
"""
import logging
import operator
import time
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import AgentExecutionLog, EmailDraft, Lead
from app.services.company import get_company_config
from app.services.emails import generate_email
from app.services.extraction import analyze_lead
from app.services.leads import (
    apply_qualification, ensure_follow_up, find_duplicates, log_interaction, normalize_phone,
)
from app.services.scoring import score_lead

logger = logging.getLogger(__name__)

CRITICAL_FIELDS = {"budget", "timeline", "requirement", "service_category"}


class LeadState(TypedDict, total=False):
    run_id: str
    user_id: int | None
    sender_name: str
    input: dict
    existing_lead_id: int | None
    allow_duplicate: bool
    auto_followup: bool
    analysis: dict
    qualification: dict
    score: dict
    lead_id: int | None
    duplicates: list[dict]
    follow_up_task_id: int | None
    email_draft_id: int | None
    requires_approval: bool
    status: str  # completed | awaiting_approval | duplicate | invalid | failed
    failed: bool
    errors: Annotated[list[str], operator.add]
    trace: Annotated[list[dict], operator.add]
    response: dict


def _db(config: RunnableConfig) -> Session:
    return config["configurable"]["db"]


def _safe_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _safe_json(v) for k, v in value.items() if k != "db"}
    if isinstance(value, list):
        return [_safe_json(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def traced(name: str):
    """Wrap a node: time it, capture failures, append to trace and persist an execution log."""
    def decorator(fn):
        def wrapper(state: LeadState, config: RunnableConfig) -> dict:
            db = _db(config)
            start = time.perf_counter()
            try:
                update = fn(state, config) or {}
                status, error = update.pop("_status", "success"), None
            except Exception as exc:  # fail safely: record and route to final_response
                logger.exception("Workflow node %s failed", name)
                db.rollback()
                update, status, error = {"failed": True, "errors": [f"{name}: {exc}"]}, "error", str(exc)
            duration = int((time.perf_counter() - start) * 1000)
            output = {k: v for k, v in update.items() if k not in ("trace", "errors")}
            try:
                db.add(AgentExecutionLog(
                    run_id=state["run_id"], lead_id=update.get("lead_id") or state.get("lead_id"),
                    user_id=state.get("user_id"), node=name, status=status,
                    input=None if name != "lead_input" else _safe_json(state.get("input")),
                    output=_safe_json(output), error=error, duration_ms=duration,
                ))
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Could not persist execution log for %s", name)
            update.setdefault("trace", [])
            update["trace"] = update["trace"] + [{"node": name, "status": status, "duration_ms": duration, "error": error}]
            return update
        wrapper.__name__ = name
        return wrapper
    return decorator


# ---------------- Nodes ----------------
@traced("lead_input")
def lead_input(state: LeadState, config: RunnableConfig) -> dict:
    data = dict(state.get("input") or {})
    problems = []
    if not (data.get("name") or "").strip():
        problems.append("Customer name is required.")
    if not (data.get("email") or data.get("phone")):
        problems.append("At least one contact method (email or phone) is required.")
    if data.get("email"):
        data["email"] = data["email"].strip().lower()
    if problems:
        return {"failed": True, "status": "invalid", "errors": problems, "_status": "error"}
    return {"input": data}


@traced("extract_information")
def extract_information(state: LeadState, config: RunnableConfig) -> dict:
    company = get_company_config(_db(config))
    analysis = analyze_lead(state["input"], company["services"])
    return {"analysis": analysis}


@traced("qualify_lead")
def qualify_lead(state: LeadState, config: RunnableConfig) -> dict:
    fields = state["analysis"]["fields"]
    missing = fields["missing_info"]
    critical_missing = sorted(CRITICAL_FIELDS & set(missing))
    scoreable = bool(fields.get("requirement") or fields.get("service_category"))
    disqualifiers = []
    if fields.get("intent") == "low":
        disqualifiers.append("Customer is only exploring")
    if fields.get("sentiment") == "negative":
        disqualifiers.append("Negative sentiment detected — handle with care")
    return {"qualification": {
        "scoreable": scoreable,
        "missing_info": missing,
        "critical_missing": critical_missing,
        "needs_more_info": len(critical_missing) >= 2,
        "flags": disqualifiers,
    }}


@traced("score_lead")
def score_lead_node(state: LeadState, config: RunnableConfig) -> dict:
    company = get_company_config(_db(config))
    return {"score": score_lead(state["analysis"]["fields"], company).to_dict()}


@traced("crm_update")
def crm_update(state: LeadState, config: RunnableConfig) -> dict:
    db = _db(config)
    data, fields = state["input"], state["analysis"]["fields"]
    lead = db.get(Lead, state["existing_lead_id"]) if state.get("existing_lead_id") else None

    if lead is None:
        dups = find_duplicates(db, data.get("email"), data.get("phone"))
        if dups and not state.get("allow_duplicate"):
            info = [{"id": d.id, "name": d.name, "email": d.email, "phone": d.phone, "status": d.status} for d in dups]
            # Record the repeat inquiry on the existing record instead of creating a duplicate
            log_interaction(db, dups[0].id, "system", "Repeat inquiry received (duplicate submission blocked)",
                            state.get("user_id"), {"message": (data.get("message") or "")[:1000], "source": data.get("source")})
            db.commit()
            return {"duplicates": info, "lead_id": dups[0].id, "status": "duplicate", "_status": "skipped"}
        lead = Lead(
            name=data["name"].strip(), email=data.get("email"), phone=data.get("phone"),
            phone_normalized=normalize_phone(data.get("phone")), company=data.get("company"),
            location=data.get("location"), requirement=data.get("requirement"), budget=data.get("budget"),
            message=data.get("message"), source=data.get("source") or "Website", status="New",
            owner_id=data.get("owner_id"),
        )
        db.add(lead)
        db.flush()
        log_interaction(db, lead.id, "system", f"Lead created from {lead.source}", state.get("user_id"))

    score = state.get("score")
    if score is None:  # not scoreable yet: store a zero score so it surfaces as Cold + needs info
        score = {"total": 0, "category": "Cold", "budget_score": 0, "intent_score": 0, "urgency_score": 0,
                 "clarity_score": 0, "fit_score": 0,
                 "explanation": [{"criterion": "Insufficient information", "points": 0, "max": 100,
                                  "reason": "No requirement or service could be identified; collect details before scoring."}]}
    apply_qualification(db, lead, state["analysis"], score, state.get("user_id"))
    db.commit()
    return {"lead_id": lead.id, "score": score}


@traced("generate_followup")
def generate_followup(state: LeadState, config: RunnableConfig) -> dict:
    db = _db(config)
    lead = db.get(Lead, state["lead_id"])
    company = get_company_config(db)
    if not (state.get("auto_followup", True) and company.get("auto_generate_followups", True)):
        return {"_status": "skipped", "requires_approval": False}
    needs_info = state.get("qualification", {}).get("needs_more_info") or not state.get("qualification", {}).get("scoreable")
    purpose = "info_request" if needs_info else ("proposal" if lead.category == "Hot" else "follow_up")
    task = ensure_follow_up(
        db, lead, state.get("user_id"),
        title=("Collect missing details from " if needs_info else "Follow up with ") + lead.name,
        type_="call" if lead.category == "Hot" else "email",
    )
    draft_id = None
    if lead.email:
        email, generated_by = generate_email(db, lead, purpose, state.get("sender_name") or "The Sales Team")
        draft = EmailDraft(lead_id=lead.id, created_by_id=state.get("user_id"), subject=email.subject,
                           body=email.body, purpose=purpose, status="pending_approval", generated_by=generated_by)
        db.add(draft)
        db.flush()
        draft_id = draft.id
    db.commit()
    return {"follow_up_task_id": task.id if task else None, "email_draft_id": draft_id,
            "requires_approval": draft_id is not None}


@traced("human_approval")
def human_approval(state: LeadState, config: RunnableConfig) -> dict:
    db = _db(config)
    lead = db.get(Lead, state["lead_id"])
    log_interaction(db, lead.id, "system",
                    "AI-generated email draft awaiting salesperson approval before sending",
                    state.get("user_id"), {"email_draft_id": state["email_draft_id"]})
    db.commit()
    return {"status": "awaiting_approval"}


@traced("final_response")
def final_response(state: LeadState, config: RunnableConfig) -> dict:
    status = state.get("status") or ("failed" if state.get("failed") else "completed")
    score = state.get("score") or {}
    q = state.get("qualification") or {}
    messages = {
        "invalid": "Lead could not be processed: " + "; ".join(state.get("errors") or []),
        "failed": "The workflow hit an error and stopped safely. " + "; ".join(state.get("errors") or []),
        "duplicate": "A lead with this email/phone already exists; the inquiry was added to the existing record.",
        "awaiting_approval": f"Lead scored {score.get('total', 0)}/100 ({score.get('category', '-')}). "
                             "A follow-up email draft is waiting for your approval.",
        "completed": f"Lead scored {score.get('total', 0)}/100 ({score.get('category', '-')}).",
    }
    if q.get("critical_missing") and status in ("completed", "awaiting_approval"):
        messages[status] += " Missing: " + ", ".join(q["critical_missing"]) + "."
    return {"status": status, "response": {
        "run_id": state["run_id"], "status": status, "message": messages.get(status, status),
        "lead_id": state.get("lead_id"), "score": score or None, "qualification": q or None,
        "extraction": (state.get("analysis") or {}).get("extraction"),
        "extraction_method": (state.get("analysis") or {}).get("method"),
        "fields": (state.get("analysis") or {}).get("fields"),
        "duplicates": state.get("duplicates") or [], "follow_up_task_id": state.get("follow_up_task_id"),
        "email_draft_id": state.get("email_draft_id"), "requires_approval": bool(state.get("requires_approval")),
        "errors": state.get("errors") or [],
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }}


# ---------------- Routing ----------------
def route_after_input(state: LeadState) -> str:
    return "final_response" if state.get("failed") else "extract_information"


def route_after_extraction(state: LeadState) -> str:
    return "final_response" if state.get("failed") else "qualify_lead"


def route_after_qualification(state: LeadState) -> str:
    if state.get("failed"):
        return "final_response"
    return "score_lead" if state["qualification"]["scoreable"] else "crm_update"


def route_after_scoring(state: LeadState) -> str:
    return "final_response" if state.get("failed") else "crm_update"


def route_after_crm(state: LeadState) -> str:
    if state.get("failed") or state.get("status") == "duplicate":
        return "final_response"
    return "generate_followup"


def route_after_followup(state: LeadState) -> str:
    if not state.get("failed") and state.get("requires_approval"):
        return "human_approval"
    return "final_response"


def build_graph():
    g = StateGraph(LeadState)
    for name, fn in [
        ("lead_input", lead_input), ("extract_information", extract_information), ("qualify_lead", qualify_lead),
        ("score_lead", score_lead_node), ("crm_update", crm_update), ("generate_followup", generate_followup),
        ("human_approval", human_approval), ("final_response", final_response),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "lead_input")
    g.add_conditional_edges("lead_input", route_after_input, ["extract_information", "final_response"])
    g.add_conditional_edges("extract_information", route_after_extraction, ["qualify_lead", "final_response"])
    g.add_conditional_edges("qualify_lead", route_after_qualification, ["score_lead", "crm_update", "final_response"])
    g.add_conditional_edges("score_lead", route_after_scoring, ["crm_update", "final_response"])
    g.add_conditional_edges("crm_update", route_after_crm, ["generate_followup", "final_response"])
    g.add_conditional_edges("generate_followup", route_after_followup, ["human_approval", "final_response"])
    g.add_edge("human_approval", "final_response")
    g.add_edge("final_response", END)
    return g.compile()


lead_graph = build_graph()


def run_lead_workflow(db: Session, lead_input_data: dict, user_id: int | None = None, sender_name: str | None = None,
                      existing_lead_id: int | None = None, allow_duplicate: bool = False,
                      auto_followup: bool = True) -> dict:
    state: LeadState = {
        "run_id": uuid.uuid4().hex, "user_id": user_id, "sender_name": sender_name or "The Sales Team",
        "input": lead_input_data, "existing_lead_id": existing_lead_id, "allow_duplicate": allow_duplicate,
        "auto_followup": auto_followup, "errors": [], "trace": [],
    }
    final = lead_graph.invoke(state, config={"configurable": {"db": db}})
    return {**final["response"], "trace": final.get("trace", [])}


GRAPH_NODES = ["lead_input", "extract_information", "qualify_lead", "score_lead", "crm_update",
               "generate_followup", "human_approval", "final_response"]
