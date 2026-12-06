"""Transparent, rule-based lead scoring (0-100).

The LLM never assigns points. Each criterion below maps already-extracted facts to points
with a written reason, so every score can be audited.

  Budget suitability     25
  Purchase intent        25
  Urgency                20
  Requirement clarity    15
  Service/location fit   15
"""
from dataclasses import asdict, dataclass, field

from app.services.company import match_area

INTENT_POINTS = {"high": 25, "medium": 15, "low": 5, "unknown": 0}
URGENCY_POINTS = {"high": 20, "medium": 12, "low": 5, "unknown": 0}


@dataclass
class ScoreResult:
    total: int
    category: str
    budget_score: int
    intent_score: int
    urgency_score: int
    clarity_score: int
    fit_score: int
    explanation: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def categorize(total: int) -> str:
    if total >= 80:
        return "Hot"
    if total >= 50:
        return "Warm"
    return "Cold"


CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$", "AUD": "A$", "INR": "₹"}


def _fmt(amount: float, currency: str) -> str:
    symbol = CURRENCY_SYMBOLS.get(currency.upper())
    return f"{symbol}{amount:,.0f}" if symbol else f"{currency} {amount:,.0f}"


def score_budget(budget: float | None, service: str | None, services: list[dict], currency: str) -> tuple[int, str]:
    if budget in (None, 0):
        return 0, "No budget stated (0/25)."
    svc = next((s for s in services if s["name"] == service), None)
    if svc is None:
        return 10, f"Budget of {_fmt(budget, currency)} stated but no matching service to compare against (10/25)."
    minimum = float(svc.get("min_budget", 0) or 0)
    if minimum <= 0 or budget >= minimum:
        return 25, f"Budget {_fmt(budget, currency)} meets the {service} minimum of {_fmt(minimum, currency)} (25/25)."
    ratio = budget / minimum
    if ratio >= 0.6:
        return 15, f"Budget {_fmt(budget, currency)} is {ratio:.0%} of the {service} minimum {_fmt(minimum, currency)} (15/25)."
    return 5, f"Budget {_fmt(budget, currency)} is well below the {service} minimum {_fmt(minimum, currency)} (5/25)."


def score_intent(intent: str | None) -> tuple[int, str]:
    intent = intent or "unknown"
    pts = INTENT_POINTS.get(intent, 0)
    label = {"high": "Strong buying signals (quote/proposal/ready to start)", "medium": "Actively interested",
             "low": "Only exploring", "unknown": "Purchase intent not expressed"}[intent if intent in INTENT_POINTS else "unknown"]
    return pts, f"{label} — intent '{intent}' ({pts}/25)."


def score_urgency(urgency: str | None, timeline: str | None) -> tuple[int, str]:
    urgency = urgency or "unknown"
    pts = URGENCY_POINTS.get(urgency, 0)
    detail = f" Timeline stated: \"{timeline}\"." if timeline else ""
    label = {"high": "Needed within a month", "medium": "Needed in 1-3 months", "low": "Longer than 3 months / no rush",
             "unknown": "No timeline given"}[urgency if urgency in URGENCY_POINTS else "unknown"]
    return pts, f"{label} — urgency '{urgency}' ({pts}/20).{detail}"


def score_clarity(requirement: str | None, service: str | None) -> tuple[int, str]:
    words = len((requirement or "").split())
    if service and words >= 8:
        return 15, f"Clear, detailed requirement mapped to {service} (15/15)."
    if service:
        return 10, f"Requirement maps to {service} but has limited detail (10/15)."
    if words >= 5:
        return 5, "Requirement described but does not map to an offered service (5/15)."
    return 0, "Requirement unclear or missing (0/15)."


def score_fit(service: str | None, location: str | None, areas: list[str]) -> tuple[int, str]:
    pts, reasons = 0, []
    if service:
        pts += 8
        reasons.append(f"we offer {service} (+8)")
    else:
        reasons.append("no matching service (+0)")
    area = match_area(location, areas)
    if area:
        pts += 7
        reasons.append(f"{location} is within our service area (+7)")
    elif location:
        reasons.append(f"{location} is outside our service areas (+0)")
    else:
        reasons.append("location unknown (+0)")
    return pts, f"Service/location fit: {', '.join(reasons)} ({pts}/15)."


def score_lead(fields: dict, company: dict) -> ScoreResult:
    services, areas, currency = company["services"], company["service_areas"], company.get("currency", "USD")
    service = fields.get("service_category")
    b, b_why = score_budget(fields.get("budget"), service, services, currency)
    i, i_why = score_intent(fields.get("intent"))
    u, u_why = score_urgency(fields.get("urgency"), fields.get("timeline"))
    c, c_why = score_clarity(fields.get("requirement"), service)
    f, f_why = score_fit(service, fields.get("location"), areas)
    total = max(0, min(100, b + i + u + c + f))
    explanation = [
        {"criterion": "Budget suitability", "points": b, "max": 25, "reason": b_why},
        {"criterion": "Purchase intent", "points": i, "max": 25, "reason": i_why},
        {"criterion": "Urgency", "points": u, "max": 20, "reason": u_why},
        {"criterion": "Requirement clarity", "points": c, "max": 15, "reason": c_why},
        {"criterion": "Service/location fit", "points": f, "max": 15, "reason": f_why},
    ]
    return ScoreResult(total, categorize(total), b, i, u, c, f, explanation)
