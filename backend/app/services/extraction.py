"""Lead understanding: extract structured facts from a customer inquiry.

The LLM (when configured) returns a validated Pydantic object. Its output is then *grounded*:
values the customer did not actually state are dropped, so the model cannot invent budget,
location or category. Without an LLM, a deterministic heuristic extractor is used.
"""
import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.services.company import match_area, match_service
from app.services.llm import llm_available, structured_completion

logger = logging.getLogger(__name__)

Level = Literal["high", "medium", "low", "unknown"]


class LeadExtraction(BaseModel):
    """Structured facts about a sales inquiry. Use null / "unknown" for anything not explicitly stated."""
    requirement: str | None = Field(None, description="One-sentence description of what the customer needs, in their terms")
    service_category: str | None = Field(None, description="Exactly one of the offered service names, or null if none fits")
    location: str | None = Field(None, description="City/region explicitly mentioned by the customer, else null")
    budget: float | None = Field(None, description="Budget amount in US dollars exactly as stated (convert k=1000, million=1000000), else null")
    purchase_intent: Level = Field("unknown", description="How ready the customer is to buy")
    urgency: Level = Field("unknown", description="How soon they need it: high (<1 month), medium (1-3 months), low (>3 months)")
    timeline: str | None = Field(None, description="Timeline phrase as stated by the customer, else null")
    sentiment: Literal["positive", "neutral", "negative"] = "neutral"
    summary: str = Field("", description="Neutral 1-2 sentence summary of the inquiry; do not add facts")


CITIES = [
    "New York", "Los Angeles", "San Francisco", "San Jose", "San Diego", "Seattle", "Portland", "Austin", "Dallas",
    "Houston", "San Antonio", "Denver", "Phoenix", "Chicago", "Boston", "Miami", "Atlanta", "Washington",
    "Philadelphia", "Nashville", "Charlotte", "Detroit", "Minneapolis", "Salt Lake City", "Las Vegas", "Orlando",
    "Tampa", "Raleigh", "Pittsburgh", "Columbus", "Kansas City", "St. Louis", "Toronto", "London", "Remote",
]

HIGH_INTENT = ["ready to", "want to start", "looking to hire", "need a quote", "send a quote", "send me a quote",
               "proposal", "contract", "sign", "purchase", "buy", "finalize", "finalise", "budget approved",
               "approved budget", "hire you", "onboard", "get started", "start immediately", "want to proceed"]
MEDIUM_INTENT = ["interested", "looking for", "need", "would like", "planning", "require", "requirement", "want"]
LOW_INTENT = ["just exploring", "exploring", "curious", "maybe", "someday", "just browsing", "information only",
              "no plans", "not sure", "in future", "in the future", "just checking", "student project"]

HIGH_URGENCY = ["asap", "urgent", "urgently", "immediately", "this week", "next week", "right away", "within a week",
                "within 2 weeks", "within two weeks", "end of this month", "by end of month", "in 2 weeks",
                "in two weeks", "at the earliest", "tomorrow"]
MEDIUM_URGENCY = ["next month", "within a month", "1-2 months", "2-3 months", "within 3 months", "this quarter",
                  "couple of months", "soon", "in a month", "6 weeks", "few weeks"]
LOW_URGENCY = ["next year", "no rush", "6 months", "six months", "eventually", "not urgent", "later this year",
               "no hurry", "long term", "next quarter"]

POSITIVE = ["great", "excited", "love", "impressed", "happy", "thanks", "thank you", "excellent", "good", "appreciate", "keen"]
NEGATIVE = ["disappointed", "frustrated", "bad", "terrible", "angry", "poor", "unhappy", "issue", "problem", "worst",
            "expensive", "complaint", "failed"]

_BUDGET_RE = re.compile(
    r"(\$|usd)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*(million|mm|m\b|k\b|thousand)?(\s*(?:usd|dollars|bucks)\b)?",
    re.IGNORECASE,
)
_MULTIPLIERS = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6}


def parse_budget(text: str | None) -> float | None:
    """Find a stated budget in free text. Only considers numbers near budget words or currency markers."""
    if not text:
        return None
    lowered = text.lower()
    candidates = []
    for m in _BUDGET_RE.finditer(lowered):
        raw, unit = m.group(2), (m.group(3) or "").lower()
        prefix = lowered[max(0, m.start() - 25):m.start()]
        has_currency = bool(m.group(1) or m.group(4))
        near_budget = any(w in prefix for w in ("budget", "spend", "around", "up to", "approx", "cost", "price", "about"))
        if not (unit or has_currency or near_budget):
            continue
        value = float(raw.replace(",", "")) * _MULTIPLIERS.get(unit, 1)
        if value >= 1000:
            candidates.append(value)
    return max(candidates) if candidates else None


def contains_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def _level(text: str, high: list[str], medium: list[str], low: list[str]) -> str:
    for level, words in (("low", low), ("high", high), ("medium", medium)):
        if any(contains_phrase(text, k) for k in words):
            return level
    return "unknown"


def _find_phrase(text: str, phrases: list[str]) -> str | None:
    return next((p for p in phrases if contains_phrase(text, p)), None)


def heuristic_extract(text: str, services: list[dict]) -> LeadExtraction:
    lowered = f" {text.lower()} "
    location = next((c for c in CITIES if re.search(rf"\b{re.escape(c.lower())}\b", lowered)), None)
    pos = sum(contains_phrase(lowered, w) for w in POSITIVE)
    neg = sum(contains_phrase(lowered, w) for w in NEGATIVE)
    sentiment = "positive" if pos > neg else "negative" if neg > pos else "neutral"
    category = match_service(text, services)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if s.strip()]
    # Prefer the sentence that actually names the service over greetings like "Hi, we run X."
    first_sentence = next((s for s in sentences if match_service(s, services)), sentences[0] if sentences else None)
    first_sentence = first_sentence[:300] if first_sentence else None
    timeline = _find_phrase(lowered, HIGH_URGENCY + MEDIUM_URGENCY + LOW_URGENCY)
    return LeadExtraction(
        requirement=first_sentence if category else None,  # don't treat small talk as a requirement
        service_category=category,
        location=location,
        budget=parse_budget(text),
        purchase_intent=_level(lowered, HIGH_INTENT, MEDIUM_INTENT, LOW_INTENT),
        urgency=_level(lowered, HIGH_URGENCY, MEDIUM_URGENCY, LOW_URGENCY),
        timeline=timeline,
        sentiment=sentiment,
        summary=(first_sentence or "")[:300],
    )


def llm_extract(text: str, services: list[dict]) -> LeadExtraction | None:
    if not llm_available():
        return None
    service_names = ", ".join(s["name"] for s in services)
    prompt = (
        "You are a sales analyst extracting facts from a customer inquiry for a CRM.\n"
        "Rules:\n"
        "- Only extract information the customer explicitly stated. Never guess or invent values.\n"
        "- If a field is not stated, return null (or \"unknown\" for intent/urgency).\n"
        f"- service_category must be exactly one of: {service_names}; or null if none fits.\n"
        "- purchase_intent: high = ready to buy/asked for quote/proposal; medium = actively interested; low = exploring.\n"
        "- urgency: high = needed within 1 month; medium = 1-3 months; low = more than 3 months or no rush.\n\n"
        f"Customer inquiry:\n\"\"\"\n{text}\n\"\"\""
    )
    try:
        return structured_completion(prompt, LeadExtraction)
    except Exception:
        logger.exception("LLM extraction failed; falling back to heuristics")
        return None


def ground_extraction(ext: LeadExtraction, text: str, services: list[dict]) -> LeadExtraction:
    """Drop values that are not supported by the source text, preventing hallucinated facts."""
    lowered = text.lower()
    valid_services = {s["name"] for s in services}
    if ext.service_category and ext.service_category not in valid_services:
        ext.service_category = match_service(text, services)
    if ext.location and ext.location.lower().split(",")[0].strip() not in lowered:
        ext.location = None
    if ext.budget is not None:
        stated = parse_budget(text)
        if stated is None or abs(stated - ext.budget) > max(1.0, 0.05 * stated):
            ext.budget = stated  # use the value literally parsed from the text (or None)
    if ext.timeline and ext.timeline.lower() not in lowered:
        ext.timeline = None
    return ext


def compute_missing(lead_fields: dict) -> list[str]:
    missing = []
    if not (lead_fields.get("requirement") or lead_fields.get("service_category")):
        missing.append("requirement")
    if not lead_fields.get("service_category"):
        missing.append("service_category")
    if lead_fields.get("budget") in (None, 0):
        missing.append("budget")
    if not lead_fields.get("location"):
        missing.append("location")
    if lead_fields.get("urgency") in (None, "unknown"):
        missing.append("timeline")
    if not lead_fields.get("phone"):
        missing.append("phone")
    if not lead_fields.get("email"):
        missing.append("email")
    return missing


def analyze_lead(form: dict, services: list[dict], use_llm: bool = True) -> dict:
    """Combine customer-provided form fields with extraction from free text.

    Form fields supplied by the customer always win; extracted values only fill gaps.
    Returns a dict with merged fields, the raw extraction, the method used and missing info.
    """
    text = "\n".join(filter(None, [form.get("requirement"), form.get("message")])).strip()
    method = "heuristic"
    ext = None
    if text and use_llm:
        ext = llm_extract(text, services)
        if ext is not None:
            method = "llm"
            ext = ground_extraction(ext, text, services)
    if ext is None:
        ext = heuristic_extract(text, services) if text else LeadExtraction()

    category = match_service(form.get("requirement"), services) or ext.service_category
    merged = {
        "requirement": form.get("requirement") or ext.requirement,
        "service_category": category,
        "location": form.get("location") or ext.location,
        "budget": form.get("budget") if form.get("budget") not in (None, 0) else ext.budget,
        "intent": ext.purchase_intent,
        "urgency": ext.urgency,
        "sentiment": ext.sentiment,
        "timeline": ext.timeline,
        "summary": ext.summary,
        "phone": form.get("phone"),
        "email": form.get("email"),
    }
    merged["missing_info"] = compute_missing(merged)
    return {"fields": merged, "extraction": ext.model_dump(), "method": method}
