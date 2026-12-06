"""Lead domain helpers: duplicate detection, qualification persistence, follow-up scheduling."""
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import FollowUpTask, Interaction, Lead, LeadScore
from app.services.company import get_company_config
from app.services.extraction import analyze_lead
from app.services.scoring import score_lead

FOLLOW_UP_DAYS = {"Hot": 1, "Warm": 3, "Cold": 7}


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 10 else digits or None


def find_duplicates(db: Session, email: str | None, phone: str | None, exclude_id: int | None = None) -> list[Lead]:
    conditions = []
    if email:
        conditions.append(Lead.email == email.lower())
    norm = normalize_phone(phone)
    if norm:
        conditions.append(Lead.phone_normalized == norm)
    if not conditions:
        return []
    stmt = select(Lead).where(or_(*conditions))
    if exclude_id:
        stmt = stmt.where(Lead.id != exclude_id)
    return list(db.scalars(stmt))


def suggest_follow_up_date(category: str | None, today: date | None = None) -> date:
    today = today or date.today()
    due = today + timedelta(days=FOLLOW_UP_DAYS.get(category or "Cold", 7))
    while due.weekday() >= 5:  # skip weekends
        due += timedelta(days=1)
    return due


def log_interaction(db: Session, lead_id: int, type_: str, summary: str, user_id: int | None = None,
                    details: dict | None = None) -> Interaction:
    item = Interaction(lead_id=lead_id, type=type_, summary=summary, user_id=user_id, details=details)
    db.add(item)
    return item


def qualify_and_score(db: Session, lead: Lead, user_id: int | None = None) -> LeadScore:
    """Run extraction + rule-based scoring for a lead and persist the result."""
    company = get_company_config(db)
    analysis = analyze_lead(lead_form(lead), company["services"])
    result = score_lead(analysis["fields"], company)
    return apply_qualification(db, lead, analysis, result.to_dict(), user_id)


def apply_qualification(db: Session, lead: Lead, analysis: dict, result: dict, user_id: int | None = None) -> LeadScore:
    """Persist extracted facts and a score onto the lead, keeping score history."""
    fields = analysis["fields"]
    lead.service_category = fields.get("service_category") or lead.service_category
    lead.location = lead.location or fields.get("location")
    if lead.budget in (None, 0) and fields.get("budget"):
        lead.budget = fields["budget"]
    lead.requirement = lead.requirement or fields.get("requirement")
    lead.intent, lead.urgency, lead.sentiment = fields["intent"], fields["urgency"], fields["sentiment"]
    lead.missing_info = fields["missing_info"]
    lead.ai_summary = fields.get("summary") or lead.ai_summary
    lead.score, lead.category = result["total"], result["category"]

    score = LeadScore(
        lead_id=lead.id, total_score=result["total"], category=result["category"],
        budget_score=result["budget_score"], intent_score=result["intent_score"], urgency_score=result["urgency_score"],
        clarity_score=result["clarity_score"], fit_score=result["fit_score"], explanation=result["explanation"],
        extraction={**analysis["extraction"], "merged": fields}, method=analysis["method"],
    )
    db.add(score)
    log_interaction(db, lead.id, "ai_qualification",
                    f"AI qualification: {result['total']}/100 ({result['category']}) via {analysis['method']} extraction",
                    user_id, {"score": result["total"], "category": result["category"], "missing_info": fields["missing_info"]})
    return score


def lead_form(lead: Lead) -> dict:
    return {
        "name": lead.name, "email": lead.email, "phone": lead.phone, "location": lead.location,
        "requirement": lead.requirement, "budget": lead.budget, "message": lead.message,
    }


def ensure_follow_up(db: Session, lead: Lead, user_id: int | None = None, title: str | None = None,
                     type_: str = "email") -> FollowUpTask | None:
    """Create a follow-up task for the lead if it doesn't already have a pending one."""
    if lead.status in ("Converted", "Lost"):
        return None
    pending = db.scalar(select(FollowUpTask).where(FollowUpTask.lead_id == lead.id, FollowUpTask.status == "pending"))
    if pending:
        return pending
    task = FollowUpTask(
        lead_id=lead.id, assigned_to_id=lead.owner_id or user_id, type=type_,
        title=title or f"Follow up with {lead.name} ({lead.category or 'Unscored'} lead)",
        due_date=suggest_follow_up_date(lead.category),
        notes=("Missing info to collect: " + ", ".join(lead.missing_info)) if lead.missing_info else None,
    )
    db.add(task)
    return task


def mark_contacted(lead: Lead) -> None:
    lead.last_contacted_at = datetime.now(timezone.utc)
    if lead.status == "New":
        lead.status = "Contacted"
