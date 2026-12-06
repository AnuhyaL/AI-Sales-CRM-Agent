from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FollowUpTask, Lead, User
from app.schemas import FollowUpCreate, FollowUpOut, FollowUpUpdate
from app.security import get_current_user
from app.services.leads import log_interaction, suggest_follow_up_date

router = APIRouter(prefix="/api/follow-ups", tags=["follow-ups"])


def to_out(t: FollowUpTask) -> FollowUpOut:
    out = FollowUpOut.model_validate(t)
    out.lead_name, out.lead_category = t.lead.name, t.lead.category
    out.is_overdue = t.status == "pending" and t.due_date < date.today()
    return out


@router.get("", response_model=list[FollowUpOut])
def list_follow_ups(
    view: str = Query("all", pattern="^(all|overdue|today|upcoming|completed)$"),
    lead_id: int | None = None,
    mine: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    today = date.today()
    stmt = select(FollowUpTask)
    if view == "overdue":
        stmt = stmt.where(FollowUpTask.status == "pending", FollowUpTask.due_date < today)
    elif view == "today":
        stmt = stmt.where(FollowUpTask.status == "pending", FollowUpTask.due_date == today)
    elif view == "upcoming":
        stmt = stmt.where(FollowUpTask.status == "pending", FollowUpTask.due_date >= today)
    elif view == "completed":
        stmt = stmt.where(FollowUpTask.status == "completed")
    if lead_id:
        stmt = stmt.where(FollowUpTask.lead_id == lead_id)
    if mine:
        stmt = stmt.where(FollowUpTask.assigned_to_id == user.id)
    stmt = stmt.order_by(FollowUpTask.due_date.desc() if view == "completed" else FollowUpTask.due_date).limit(200)
    return [to_out(t) for t in db.scalars(stmt)]


@router.get("/summary")
def follow_up_summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    today = date.today()
    pending = list(db.scalars(select(FollowUpTask).where(FollowUpTask.status == "pending")))
    return {
        "overdue": sum(t.due_date < today for t in pending),
        "today": sum(t.due_date == today for t in pending),
        "this_week": sum(today < t.due_date <= today + timedelta(days=7) for t in pending),
        "pending": len(pending),
    }


@router.get("/suggest-date")
def suggest_date(lead_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    due = suggest_follow_up_date(lead.category)
    return {"due_date": due, "reason": f"{lead.category or 'Unscored'} leads are followed up within "
                                       f"{ {'Hot': 1, 'Warm': 3}.get(lead.category, 7)} business day(s)."}


@router.post("", response_model=FollowUpOut, status_code=201)
def create_follow_up(payload: FollowUpCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lead = db.get(Lead, payload.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    task = FollowUpTask(**payload.model_dump(exclude={"due_date", "assigned_to_id"}),
                        due_date=payload.due_date or suggest_follow_up_date(lead.category),
                        assigned_to_id=payload.assigned_to_id or user.id)
    db.add(task)
    log_interaction(db, lead.id, "system", f"Follow-up scheduled: {task.title} on {task.due_date}", user.id)
    db.commit()
    return to_out(task)


@router.patch("/{task_id}", response_model=FollowUpOut)
def update_follow_up(task_id: int, payload: FollowUpUpdate, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    task = db.get(FollowUpTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(task, k, v)
    if changes.get("status") == "completed":
        task.completed_at = datetime.now(timezone.utc)
        log_interaction(db, task.lead_id, task.type if task.type in ("call", "email", "meeting") else "note",
                        f"Follow-up completed: {task.title}", user.id)
        task.lead.last_contacted_at = task.completed_at
        if task.lead.status == "New":
            task.lead.status = "Contacted"
    db.commit()
    return to_out(task)


@router.delete("/{task_id}", status_code=204)
def delete_follow_up(task_id: int, confirm: bool = False, db: Session = Depends(get_db),
                     _: User = Depends(get_current_user)):
    if not confirm:
        raise HTTPException(status_code=400, detail="Deletion requires confirm=true")
    task = db.get(FollowUpTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    db.delete(task)
    db.commit()
