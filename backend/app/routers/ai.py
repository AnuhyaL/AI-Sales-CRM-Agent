"""AI endpoints: LangGraph qualification workflow, sales assistant chat, execution logs, settings."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.assistant import chat, execute_confirmed_action, pending_actions
from app.agent.workflow import GRAPH_NODES, run_lead_workflow
from app.config import get_settings
from app.database import get_db
from app.models import AgentExecutionLog, Conversation, Lead, LeadScore, User
from app.schemas import (
    ChatRequest, ChatResponse, CompanySettings, ConfirmActionRequest, PublicInquiry, QualifyRequest,
)
from app.security import ai_rate_limit, get_current_user, public_rate_limit, require_roles
from app.services.company import get_company_config, save_company_config
from app.services.extraction import analyze_lead
from app.services.llm import llm_status
from app.services.rag import get_embedder
from app.services.scoring import score_lead

router = APIRouter(prefix="/api", tags=["ai agent"])


# ---------- LangGraph workflow ----------
@router.post("/agent/qualify")
def qualify(payload: QualifyRequest, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    """Run the full 8-node LangGraph workflow on a new inquiry (creates/updates the CRM record)."""
    data = payload.model_dump(exclude={"allow_duplicate"})
    data["owner_id"] = user.id if user.role == "sales" else None
    return run_lead_workflow(db, data, user.id, user.full_name, allow_duplicate=payload.allow_duplicate)


@router.post("/agent/preview")
def preview(payload: QualifyRequest, db: Session = Depends(get_db), _: User = Depends(ai_rate_limit)):
    """Extraction + scoring only, without saving anything (what-if analysis)."""
    company = get_company_config(db)
    analysis = analyze_lead(payload.model_dump(), company["services"])
    return {"analysis": analysis, "score": score_lead(analysis["fields"], company).to_dict()}


@router.get("/agent/graph")
def graph(_: User = Depends(get_current_user)):
    return {"nodes": GRAPH_NODES, "edges": [
        ["lead_input", "extract_information", "valid input"], ["lead_input", "final_response", "invalid input"],
        ["extract_information", "qualify_lead", "ok"], ["extract_information", "final_response", "error"],
        ["qualify_lead", "score_lead", "scoreable"], ["qualify_lead", "crm_update", "insufficient info"],
        ["score_lead", "crm_update", "ok"], ["crm_update", "generate_followup", "saved"],
        ["crm_update", "final_response", "duplicate / error"], ["generate_followup", "human_approval", "draft needs approval"],
        ["generate_followup", "final_response", "no draft"], ["human_approval", "final_response", "queued"],
    ]}


@router.get("/agent/runs")
def runs(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    logs = list(db.scalars(select(AgentExecutionLog).order_by(AgentExecutionLog.created_at.desc()).limit(limit * 8)))
    grouped: dict[str, dict] = {}
    for log in logs:
        run = grouped.setdefault(log.run_id, {"run_id": log.run_id, "lead_id": log.lead_id, "started_at": log.created_at,
                                              "steps": [], "status": "success"})
        run["lead_id"] = run["lead_id"] or log.lead_id
        run["started_at"] = min(run["started_at"], log.created_at)
        run["steps"].append({"node": log.node, "status": log.status, "duration_ms": log.duration_ms, "error": log.error})
        if log.status == "error":
            run["status"] = "error"
    result = list(grouped.values())[:limit]
    names = dict(db.execute(select(Lead.id, Lead.name).where(Lead.id.in_([r["lead_id"] for r in result if r["lead_id"]]))).all())
    for r in result:
        r["steps"].reverse()
        r["lead_name"] = names.get(r["lead_id"])
    return result


@router.get("/agent/recent-scores")
def recent_scores(limit: int = Query(15, ge=1, le=50), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.execute(select(LeadScore, Lead.name).join(Lead).order_by(LeadScore.created_at.desc()).limit(limit)).all()
    return [{"id": s.id, "lead_id": s.lead_id, "lead_name": n, "total_score": s.total_score, "category": s.category,
             "method": s.method, "created_at": s.created_at} for s, n in rows]


# ---------- Public website inquiry (unauthenticated, rate-limited) ----------
@router.post("/public/inquiries", status_code=201, dependencies=[Depends(public_rate_limit)])
def public_inquiry(payload: PublicInquiry, db: Session = Depends(get_db)):
    if payload.website:  # honeypot filled -> bot; respond OK without saving
        return {"ok": True, "message": "Thank you! Our team will contact you shortly."}
    data = payload.model_dump(exclude={"website"})
    result = run_lead_workflow(db, data, None, None)
    if result["status"] in ("invalid", "failed"):
        raise HTTPException(status_code=422, detail="We could not process your inquiry. Please check the details.")
    # Never expose scores or internal data to the public
    return {"ok": True, "message": "Thank you! Our team will contact you shortly."}


# ---------- Sales assistant ----------
@router.post("/assistant/chat", response_model=ChatResponse)
def assistant_chat(payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    session_id = payload.session_id or uuid.uuid4().hex
    history = [{"role": c.role, "content": c.content} for c in db.scalars(
        select(Conversation).where(Conversation.user_id == user.id, Conversation.session_id == session_id)
        .order_by(Conversation.created_at.desc()).limit(10))][::-1]
    result = chat(db, user, payload.message, history, payload.lead_id)
    db.add(Conversation(user_id=user.id, session_id=session_id, role="user", content=payload.message))
    db.add(Conversation(user_id=user.id, session_id=session_id, role="assistant", content=result["reply"],
                        data={"data": result["data"], "method": result["method"]}))
    db.commit()
    return ChatResponse(session_id=session_id, **result)


@router.post("/assistant/confirm")
def assistant_confirm(payload: ConfirmActionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not payload.confirm:
        pending_actions.pop(payload.action_token, user.id)
        return {"ok": True, "message": "Action cancelled."}
    return execute_confirmed_action(db, user, payload.action_token)


@router.get("/assistant/history")
def assistant_history(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id, Conversation.session_id == session_id)
                      .order_by(Conversation.created_at).limit(100))
    return [{"role": r.role, "content": r.content, "data": (r.data or {}).get("data"), "created_at": r.created_at} for r in rows]


# ---------- Settings ----------
@router.get("/settings/company")
def get_company(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_company_config(db)


@router.put("/settings/company")
def put_company(payload: CompanySettings, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    for svc in payload.services:
        if not isinstance(svc.get("name"), str) or not svc["name"].strip():
            raise HTTPException(status_code=422, detail="Each service needs a name")
        try:
            svc["min_budget"] = float(svc.get("min_budget") or 0)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"Invalid min_budget for {svc['name']}")
        svc["keywords"] = [str(k).strip().lower() for k in svc.get("keywords", []) if str(k).strip()]
    return save_company_config(db, payload.model_dump())


@router.get("/settings/system")
def system_status(_: User = Depends(get_current_user)):
    s = get_settings()
    return {
        "llm": llm_status(),
        "embeddings": {"provider": get_embedder().name, "model": s.embedding_model if get_embedder().name == "fastembed" else "hashing"},
        "database": "postgresql" if s.database_url.startswith("postgres") else "sqlite",
        "email_delivery": "smtp" if s.smtp_host else "simulated",
        "rate_limit": f"{s.ai_rate_limit} AI requests / {s.ai_rate_window_seconds}s per user",
    }
