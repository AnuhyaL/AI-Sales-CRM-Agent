import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agent.workflow import run_lead_workflow
from app.database import get_db
from app.models import LEAD_CATEGORIES, LEAD_SOURCES, LEAD_STATUSES, Lead, User
from app.schemas import (
    InteractionCreate, InteractionOut, LeadCreate, LeadListOut, LeadOut, LeadScoreOut, LeadUpdate, StatusUpdate,
)
from app.security import ai_rate_limit, get_current_user, require_roles
from app.services.leads import find_duplicates, log_interaction, mark_contacted, normalize_phone

router = APIRouter(prefix="/api/leads", tags=["leads"])

SORTS = {
    "created_at": Lead.created_at, "score": Lead.score, "name": Lead.name, "budget": Lead.budget,
    "updated_at": Lead.updated_at,
}


def get_lead_or_404(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


def check_can_modify(user: User, lead: Lead) -> None:
    if user.role == "sales" and lead.owner_id not in (None, user.id):
        raise HTTPException(status_code=403, detail="Sales reps can only modify their own or unassigned leads")


def _filtered(q, category, status, source, location, service, owner_id):
    stmt = select(Lead)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Lead.name.ilike(like), Lead.email.ilike(like), Lead.phone.ilike(like),
                              Lead.company.ilike(like), Lead.requirement.ilike(like)))
    if category:
        stmt = stmt.where(Lead.category == category)
    if status:
        stmt = stmt.where(Lead.status == status)
    if source:
        stmt = stmt.where(Lead.source == source)
    if location:
        stmt = stmt.where(Lead.location.ilike(f"%{location}%"))
    if service:
        stmt = stmt.where(Lead.service_category == service)
    if owner_id:
        stmt = stmt.where(Lead.owner_id == owner_id)
    return stmt


@router.get("", response_model=LeadListOut)
def list_leads(
    q: str | None = Query(None, max_length=100),
    category: str | None = Query(None, pattern="^(Hot|Warm|Cold)$"),
    status: str | None = None,
    source: str | None = None,
    location: str | None = Query(None, max_length=100),
    service: str | None = None,
    owner_id: int | None = None,
    sort: str = "created_at",
    order: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if status and status not in LEAD_STATUSES:
        raise HTTPException(status_code=422, detail="Invalid status filter")
    stmt = _filtered(q, category, status, source, location, service, owner_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    col = SORTS.get(sort, Lead.created_at)
    col = col.desc().nulls_last() if order == "desc" else col.asc().nulls_last()
    items = list(db.scalars(stmt.order_by(col, Lead.id.desc()).offset((page - 1) * page_size).limit(page_size)))
    return LeadListOut(items=items, total=total, page=page, page_size=page_size)


@router.get("/meta")
def lead_meta(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    locations = [l for (l,) in db.execute(select(Lead.location).where(Lead.location.is_not(None)).distinct().order_by(Lead.location))]
    return {"statuses": LEAD_STATUSES, "categories": LEAD_CATEGORIES, "sources": LEAD_SOURCES, "locations": locations}


@router.get("/export")
def export_leads(
    q: str | None = None, category: str | None = None, status: str | None = None, source: str | None = None,
    location: str | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user),
):
    stmt = _filtered(q, category, status, source, location, None, None).order_by(Lead.created_at.desc())
    buf = io.StringIO()
    writer = csv.writer(buf)
    cols = ["id", "name", "email", "phone", "company", "location", "service_category", "budget", "source", "status",
            "score", "category", "intent", "urgency", "created_at"]
    writer.writerow(cols)
    for lead in db.scalars(stmt):
        writer.writerow([getattr(lead, c) for c in cols])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=leads-{date.today()}.csv"})


@router.get("/check-duplicate")
def check_duplicate(email: str | None = None, phone: str | None = None, exclude_id: int | None = None,
                    db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    dups = find_duplicates(db, email, phone, exclude_id)
    return {"duplicates": [{"id": d.id, "name": d.name, "email": d.email, "phone": d.phone} for d in dups]}


@router.post("", status_code=201)
def create_lead(payload: LeadCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = payload.model_dump(exclude={"run_ai", "allow_duplicate"})
    if data.get("email"):
        data["email"] = data["email"].lower()
    if not (data.get("email") or data.get("phone")):
        raise HTTPException(status_code=422, detail="Provide at least an email or a phone number")
    dups = find_duplicates(db, data.get("email"), data.get("phone"))
    if dups and not payload.allow_duplicate:
        raise HTTPException(status_code=409, detail={
            "message": "A lead with this email or phone already exists",
            "duplicates": [{"id": d.id, "name": d.name, "email": d.email, "phone": d.phone} for d in dups]})

    if payload.run_ai:
        data["owner_id"] = user.id if user.role == "sales" else None
        result = run_lead_workflow(db, data, user.id, user.full_name, allow_duplicate=True)
        if not result.get("lead_id"):
            raise HTTPException(status_code=422, detail=result.get("message"))
        lead = db.get(Lead, result["lead_id"])
        return {"lead": LeadOut.model_validate(lead), "workflow": result}

    lead = Lead(**data, phone_normalized=normalize_phone(data.get("phone")), status="New",
                owner_id=user.id if user.role == "sales" else None)
    db.add(lead)
    db.flush()
    log_interaction(db, lead.id, "system", f"Lead created manually by {user.full_name}", user.id)
    db.commit()
    return {"lead": LeadOut.model_validate(lead), "workflow": None}


@router.get("/{lead_id}")
def get_lead(lead_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    lead = get_lead_or_404(db, lead_id)
    return {
        "lead": LeadOut.model_validate(lead),
        "owner": {"id": lead.owner.id, "full_name": lead.owner.full_name} if lead.owner else None,
        "scores": [LeadScoreOut.model_validate(s) for s in lead.scores[:10]],
        "interactions": [{**InteractionOut.model_validate(i).model_dump(), "user_name": i.user.full_name if i.user else None}
                         for i in lead.interactions],
        "follow_ups": [{"id": f.id, "title": f.title, "type": f.type, "due_date": f.due_date, "status": f.status,
                        "is_overdue": f.status == "pending" and f.due_date < date.today()} for f in lead.follow_ups],
        "email_drafts": [{"id": e.id, "subject": e.subject, "status": e.status, "purpose": e.purpose,
                          "created_at": e.created_at} for e in lead.email_drafts],
    }


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lead = get_lead_or_404(db, lead_id)
    check_can_modify(user, lead)
    changes = payload.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    if "email" in changes or "phone" in changes:
        dups = find_duplicates(db, changes.get("email", lead.email), changes.get("phone", lead.phone), exclude_id=lead.id)
        if dups:
            raise HTTPException(status_code=409, detail={"message": "Another lead already uses this email or phone",
                                                         "duplicates": [{"id": d.id, "name": d.name} for d in dups]})
    if "owner_id" in changes and changes["owner_id"] and not db.get(User, changes["owner_id"]):
        raise HTTPException(status_code=422, detail="Owner not found")
    for k, v in changes.items():
        setattr(lead, k, v)
    if "phone" in changes:
        lead.phone_normalized = normalize_phone(lead.phone)
    if changes:
        log_interaction(db, lead.id, "system", "Lead details updated: " + ", ".join(sorted(changes)), user.id)
    db.commit()
    return lead


@router.patch("/{lead_id}/status", response_model=LeadOut)
def update_status(lead_id: int, payload: StatusUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lead = get_lead_or_404(db, lead_id)
    check_can_modify(user, lead)
    if lead.status != payload.status:
        old = lead.status
        lead.status = payload.status
        if payload.status != "New" and old == "New":
            mark_contacted(lead)
            lead.status = payload.status
        summary = f"Status changed from {old} to {payload.status}" + (f" — {payload.note}" if payload.note else "")
        log_interaction(db, lead.id, "status_change", summary, user.id)
        db.commit()
    return lead


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, confirm: bool = Query(False, description="Must be true to delete"),
                db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "manager"))):
    if not confirm:
        raise HTTPException(status_code=400, detail="Deletion requires explicit confirmation (confirm=true)")
    lead = get_lead_or_404(db, lead_id)
    db.delete(lead)
    db.commit()


@router.post("/{lead_id}/qualify")
def qualify_lead(lead_id: int, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    """Re-run the LangGraph qualification workflow for an existing lead."""
    lead = get_lead_or_404(db, lead_id)
    data = {"name": lead.name, "email": lead.email, "phone": lead.phone, "location": lead.location,
            "requirement": lead.requirement, "budget": lead.budget, "message": lead.message, "source": lead.source}
    result = run_lead_workflow(db, data, user.id, user.full_name, existing_lead_id=lead.id, auto_followup=False)
    db.refresh(lead)
    return {"lead": LeadOut.model_validate(lead), "workflow": result}


@router.get("/{lead_id}/scores", response_model=list[LeadScoreOut])
def lead_scores(lead_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_lead_or_404(db, lead_id).scores


@router.post("/{lead_id}/interactions", response_model=InteractionOut, status_code=201)
def add_interaction(lead_id: int, payload: InteractionCreate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    lead = get_lead_or_404(db, lead_id)
    item = log_interaction(db, lead.id, payload.type, payload.summary, user.id)
    if payload.type in ("call", "email", "meeting"):
        mark_contacted(lead)
    db.commit()
    return item
