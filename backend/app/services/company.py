"""Company configuration (services catalog and service areas) used by qualification and scoring."""
import re

from sqlalchemy.orm import Session

from app.models import AppSetting

COMPANY_KEY = "company"

DEFAULT_COMPANY = {
    "company_name": "Verdant Tech Solutions",
    "currency": "USD",
    "auto_generate_followups": True,
    "service_areas": ["Austin", "Dallas", "Houston", "San Francisco", "Seattle", "New York", "Chicago", "Boston", "Remote"],
    "services": [
        {"name": "Web Development", "min_budget": 15000,
         "keywords": ["website", "web app", "web application", "landing page", "e-commerce", "ecommerce", "portal", "web development"]},
        {"name": "Mobile App Development", "min_budget": 30000,
         "keywords": ["mobile app", "android", "ios", "app development", "flutter", "react native", "mobile application"]},
        {"name": "CRM Implementation", "min_budget": 25000,
         "keywords": ["crm", "salesforce", "hubspot", "customer relationship", "lead management", "zoho"]},
        {"name": "Digital Marketing", "min_budget": 3000,
         "keywords": ["seo", "marketing", "social media", "ads", "google ads", "campaign", "branding", "digital marketing"]},
        {"name": "Cloud Migration", "min_budget": 40000,
         "keywords": ["cloud", "aws", "azure", "gcp", "migration", "devops", "kubernetes", "infrastructure"]},
        {"name": "AI Chatbot Development", "min_budget": 20000,
         "keywords": ["chatbot", "ai", "artificial intelligence", "machine learning", "automation", "llm", "virtual assistant"]},
    ],
}


def get_company_config(db: Session) -> dict:
    row = db.get(AppSetting, COMPANY_KEY)
    if row is None:
        return DEFAULT_COMPANY
    return {**DEFAULT_COMPANY, **row.value}


def save_company_config(db: Session, value: dict) -> dict:
    row = db.get(AppSetting, COMPANY_KEY)
    if row is None:
        db.add(AppSetting(key=COMPANY_KEY, value=value))
    else:
        row.value = value
    db.commit()
    return get_company_config(db)


def match_service(text: str | None, services: list[dict]) -> str | None:
    """Return the configured service whose keywords best match the text."""
    if not text:
        return None
    lowered = text.lower()

    def has(phrase: str) -> bool:
        return re.search(rf"(?<![a-z0-9]){re.escape(phrase.lower())}(?![a-z0-9])", lowered) is not None

    best, best_hits = None, 0
    for svc in services:
        hits = sum(1 for kw in svc.get("keywords", []) if has(kw))
        if has(svc["name"]):
            hits += 2
        if hits > best_hits:
            best, best_hits = svc["name"], hits
    return best


def match_area(location: str | None, areas: list[str]) -> str | None:
    if not location:
        return None
    loc = location.lower()
    for area in areas:
        if area.lower() in loc:
            return area
    return None
