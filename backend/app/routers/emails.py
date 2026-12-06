from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import EmailDraft, Lead, User
from app.schemas import EmailDraftOut, EmailDraftUpdate, EmailGenerateRequest, EmailSendRequest
from app.security import ai_rate_limit, get_current_user
from app.services.emails import generate_email, send_email
from app.services.leads import log_interaction, mark_contacted
from app.services.rag import retrieve

router = APIRouter(prefix="/api/emails", tags=["email automation"])


def to_out(d: EmailDraft) -> EmailDraftOut:
    out = EmailDraftOut.model_validate(d)
    out.lead_name, out.lead_email = d.lead.name, d.lead.email
    return out


def get_draft(db: Session, draft_id: int) -> EmailDraft:
    draft = db.get(EmailDraft, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return draft


@router.get("", response_model=list[EmailDraftOut])
def list_drafts(status: str | None = Query(None, pattern="^(pending_approval|approved|sent|rejected)$"),
                lead_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    stmt = select(EmailDraft).order_by(EmailDraft.created_at.desc()).limit(200)
    if status:
        stmt = stmt.where(EmailDraft.status == status)
    if lead_id:
        stmt = stmt.where(EmailDraft.lead_id == lead_id)
    return [to_out(d) for d in db.scalars(stmt)]


@router.post("/generate", response_model=EmailDraftOut, status_code=201)
def generate(payload: EmailGenerateRequest, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    lead = db.get(Lead, payload.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    kb = None
    if lead.service_category:
        hits = retrieve(db, f"{lead.service_category} {lead.requirement or ''}", k=2)
        kb = "\n".join(h["content"] for h in hits if h["score"] > 0.3) or None
    email, by = generate_email(db, lead, payload.purpose, user.full_name, payload.instructions, kb)
    draft = EmailDraft(lead_id=lead.id, created_by_id=user.id, subject=email.subject, body=email.body,
                       purpose=payload.purpose, status="pending_approval", generated_by=by)
    db.add(draft)
    log_interaction(db, lead.id, "system", f"Email draft generated ({payload.purpose.replace('_', ' ')})", user.id)
    db.commit()
    return to_out(draft)


@router.patch("/{draft_id}", response_model=EmailDraftOut)
def edit_draft(draft_id: int, payload: EmailDraftUpdate, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    draft = get_draft(db, draft_id)
    if draft.status == "sent":
        raise HTTPException(status_code=400, detail="Sent emails cannot be edited")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(draft, k, v)
    draft.status = "pending_approval"  # edits require fresh approval
    db.commit()
    return to_out(draft)


@router.post("/{draft_id}/approve", response_model=EmailDraftOut)
def approve(draft_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    draft = get_draft(db, draft_id)
    if draft.status != "pending_approval":
        raise HTTPException(status_code=400, detail=f"Draft is '{draft.status}', not pending approval")
    draft.status, draft.approved_by_id = "approved", user.id
    log_interaction(db, draft.lead_id, "system", f"Email approved by {user.full_name}: {draft.subject}", user.id)
    db.commit()
    return to_out(draft)


@router.post("/{draft_id}/reject", response_model=EmailDraftOut)
def reject(draft_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    draft = get_draft(db, draft_id)
    if draft.status == "sent":
        raise HTTPException(status_code=400, detail="Email already sent")
    draft.status = "rejected"
    db.commit()
    return to_out(draft)


@router.post("/{draft_id}/send", response_model=EmailDraftOut)
def send(draft_id: int, payload: EmailSendRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    draft = get_draft(db, draft_id)
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Sending requires explicit confirmation")
    if draft.status != "approved":
        raise HTTPException(status_code=400, detail="Only approved drafts can be sent. Approve the draft first.")
    if not draft.lead.email:
        raise HTTPException(status_code=400, detail="Lead has no email address")
    try:
        mode = send_email(draft.lead.email, draft.subject, draft.body)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Email delivery failed: {exc}")
    draft.status, draft.sent_at = "sent", datetime.now(timezone.utc)
    log_interaction(db, draft.lead_id, "email", f"Email sent: {draft.subject}", user.id,
                    {"email_draft_id": draft.id, "delivery": mode, "to": draft.lead.email})
    mark_contacted(draft.lead)
    db.commit()
    return to_out(draft)


@router.delete("/{draft_id}", status_code=204)
def delete_draft(draft_id: int, confirm: bool = False, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not confirm:
        raise HTTPException(status_code=400, detail="Deletion requires confirm=true")
    draft = get_draft(db, draft_id)
    db.delete(draft)
    db.commit()
