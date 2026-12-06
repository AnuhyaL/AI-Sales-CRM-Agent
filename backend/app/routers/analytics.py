"""Analytics computed live from database records."""
from collections import OrderedDict
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LEAD_SOURCES, LEAD_STATUSES, FollowUpTask, Interaction, Lead, User
from app.security import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

FUNNEL = ["New", "Contacted", "Qualified", "Proposal Sent", "Negotiation", "Converted"]
QUALIFIED_PLUS = {"Qualified", "Proposal Sent", "Negotiation", "Converted"}


def _month_key(dt: datetime) -> str:
    return dt.strftime("%Y-%m")


@router.get("/dashboard")
def dashboard(months: int = Query(6, ge=1, le=24), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.execute(select(Lead.status, Lead.category, Lead.source, Lead.budget, Lead.created_at, Lead.score,
                             Lead.service_category, Lead.location)).all()
    total = len(rows)
    by_status = {s: 0 for s in LEAD_STATUSES}
    by_category = {"Hot": 0, "Warm": 0, "Cold": 0, "Unscored": 0}
    by_source = {s: 0 for s in LEAD_SOURCES}
    value_by_status = {s: 0.0 for s in LEAD_STATUSES}
    by_service: dict[str, int] = {}
    by_location: dict[str, int] = {}
    scores = []

    today = date.today()
    month_keys = []
    y, m = today.year, today.month
    for _ in range(months):
        month_keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    monthly = OrderedDict((k, {"month": k, "leads": 0, "converted": 0, "hot": 0}) for k in reversed(month_keys))

    for status, category, source, budget, created_at, score, service, location in rows:
        by_status[status] = by_status.get(status, 0) + 1
        by_category[category or "Unscored"] = by_category.get(category or "Unscored", 0) + 1
        by_source[source] = by_source.get(source, 0) + 1
        value_by_status[status] = value_by_status.get(status, 0) + (budget or 0)
        if service:
            by_service[service] = by_service.get(service, 0) + 1
        if location:
            by_location[location] = by_location.get(location, 0) + 1
        if score is not None:
            scores.append(score)
        key = _month_key(created_at)
        if key in monthly:
            monthly[key]["leads"] += 1
            monthly[key]["converted"] += status == "Converted"
            monthly[key]["hot"] += category == "Hot"

    converted = by_status.get("Converted", 0)
    qualified = sum(by_status.get(s, 0) for s in QUALIFIED_PLUS)
    open_value = sum(v for s, v in value_by_status.items() if s not in ("Converted", "Lost"))
    closed = converted + by_status.get("Lost", 0)

    # Funnel: a lead in a later stage has passed through earlier stages
    funnel = []
    for i, stage in enumerate(FUNNEL):
        funnel.append({"stage": stage, "count": sum(by_status.get(s, 0) for s in FUNNEL[i:])})

    recent = db.execute(
        select(Interaction, Lead.name).join(Lead, Lead.id == Interaction.lead_id)
        .order_by(Interaction.created_at.desc()).limit(8)).all()
    upcoming = db.scalars(
        select(FollowUpTask).where(FollowUpTask.status == "pending").order_by(FollowUpTask.due_date).limit(6)).all()

    return {
        "kpis": {
            "total_leads": total,
            "new_leads": by_status.get("New", 0),
            "hot_leads": by_category["Hot"],
            "warm_leads": by_category["Warm"],
            "cold_leads": by_category["Cold"],
            "qualified_leads": qualified,
            "converted_leads": converted,
            "conversion_rate": round(100 * converted / total, 1) if total else 0.0,
            "win_rate": round(100 * converted / closed, 1) if closed else 0.0,
            "pipeline_value": open_value,
            "won_value": value_by_status.get("Converted", 0),
            "average_score": round(sum(scores) / len(scores), 1) if scores else 0,
        },
        "lead_distribution": [{"name": k, "value": v} for k, v in by_category.items() if v or k != "Unscored"],
        "lead_sources": sorted([{"name": k, "value": v} for k, v in by_source.items() if v], key=lambda x: -x["value"]),
        "monthly": list(monthly.values()),
        "funnel": funnel,
        "pipeline": [{"status": s, "count": by_status.get(s, 0), "value": value_by_status.get(s, 0)} for s in LEAD_STATUSES],
        "services": sorted([{"name": k, "value": v} for k, v in by_service.items()], key=lambda x: -x["value"]),
        "locations": sorted([{"name": k, "value": v} for k, v in by_location.items()], key=lambda x: -x["value"])[:8],
        "recent_activities": [{"id": i.id, "lead_id": i.lead_id, "lead_name": name, "type": i.type, "summary": i.summary,
                               "created_at": i.created_at} for i, name in recent],
        "upcoming_follow_ups": [{"id": t.id, "lead_id": t.lead_id, "lead_name": t.lead.name, "title": t.title,
                                 "type": t.type, "due_date": t.due_date, "is_overdue": t.due_date < today,
                                 "category": t.lead.category} for t in upcoming],
        "generated_at": datetime.now(timezone.utc),
    }


@router.get("/score-distribution")
def score_distribution(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    labels = [f"{i}-{i + 9}" for i in range(0, 90, 10)] + ["90-100"]
    counts = [0] * 10
    for (score,) in db.execute(select(Lead.score).where(Lead.score.is_not(None))):
        counts[min(score // 10, 9)] += 1
    average = db.scalar(select(func.avg(Lead.score)))
    return {"buckets": [{"range": r, "count": c} for r, c in zip(labels, counts)], "average": round(average or 0, 1)}
