"""Follow-up email generation (LLM with template fallback) and approval-gated sending."""
import logging
import smtplib
from email.message import EmailMessage

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Lead
from app.services.company import get_company_config
from app.services.llm import llm_available, structured_completion

logger = logging.getLogger(__name__)

MISSING_LABELS = {
    "budget": "your approximate budget", "location": "your city/location", "timeline": "your expected timeline",
    "requirement": "a short description of what you need", "service_category": "which of our services you're interested in",
    "phone": "a phone number we can reach you on", "email": "your email address",
}


class GeneratedEmail(BaseModel):
    subject: str = Field(description="Concise email subject line")
    body: str = Field(description="Plain-text email body with greeting and sign-off")


def _questions(lead: Lead) -> list[str]:
    return [MISSING_LABELS[m] for m in (lead.missing_info or []) if m in MISSING_LABELS and m != "email"]


def template_email(lead: Lead, purpose: str, company: dict, sender: str) -> GeneratedEmail:
    first = lead.name.split()[0]
    service = lead.service_category or "your project"
    questions = _questions(lead)
    if purpose == "info_request" or (purpose == "follow_up" and len(questions) >= 2):
        asks = "\n".join(f"  • {q}" for q in questions) or "  • any additional details about your requirement"
        return GeneratedEmail(
            subject=f"Quick questions about {service} — {company['company_name']}",
            body=(f"Hi {first},\n\nThank you for reaching out to {company['company_name']} about {service}. "
                  f"To prepare an accurate recommendation, could you share:\n{asks}\n\n"
                  f"Once we have these details, we'll get back to you with next steps.\n\nBest regards,\n{sender}\n{company['company_name']}"),
        )
    if purpose == "proposal":
        return GeneratedEmail(
            subject=f"Proposal for {service} — {company['company_name']}",
            body=(f"Hi {first},\n\nThanks for the conversation about {service}. Based on your requirement"
                  f"{' (' + lead.requirement + ')' if lead.requirement else ''}, we'd like to walk you through a tailored proposal, "
                  f"including scope, timeline and pricing.\n\nWould you be available for a 30-minute call this week?\n\n"
                  f"Best regards,\n{sender}\n{company['company_name']}"),
        )
    return GeneratedEmail(
        subject=f"Following up on your {service} inquiry",
        body=(f"Hi {first},\n\nThank you for your interest in {company['company_name']}'s {service} services. "
              f"I'd love to understand your goals in more detail and share how we've helped similar clients"
              f"{' in ' + lead.location if lead.location else ''}.\n\nWould you be open to a short call in the next few days?\n\n"
              f"Best regards,\n{sender}\n{company['company_name']}"),
    )


def generate_email(db: Session, lead: Lead, purpose: str, sender: str, instructions: str | None = None,
                   kb_context: str | None = None) -> tuple[GeneratedEmail, str]:
    company = get_company_config(db)
    if not llm_available():
        return template_email(lead, purpose, company, sender), "template"
    facts = {
        "name": lead.name, "company": lead.company, "location": lead.location, "requirement": lead.requirement,
        "service": lead.service_category, "budget": lead.budget, "status": lead.status, "category": lead.category,
        "urgency": lead.urgency, "missing_information": _questions(lead), "customer_message": (lead.message or "")[:1500],
    }
    prompt = (
        f"Write a personalised {purpose.replace('_', ' ')} email from {sender} at {company['company_name']} to a sales lead.\n"
        "Use ONLY the facts below. Do not invent prices, discounts, case studies, dates or commitments.\n"
        "If missing_information is non-empty, politely ask for those details. Keep it under 160 words, plain text, "
        "friendly and professional, with a clear call to action.\n"
        f"Lead facts: {facts}\n"
        + (f"Relevant company knowledge (may reference): {kb_context[:1500]}\n" if kb_context else "")
        + (f"Salesperson instructions: {instructions}\n" if instructions else "")
    )
    try:
        return structured_completion(prompt, GeneratedEmail), "llm"
    except Exception:
        logger.exception("LLM email generation failed; using template")
        return template_email(lead, purpose, company, sender), "template"


def send_email(to: str, subject: str, body: str) -> str:
    """Send via SMTP if configured; otherwise simulate. Returns delivery mode."""
    settings = get_settings()
    if not settings.smtp_host:
        logger.info("SMTP not configured; simulated send to %s: %s", to, subject)
        return "simulated"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)
    return "smtp"
