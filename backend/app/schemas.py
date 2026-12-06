"""Pydantic request/response schemas."""
import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import LEAD_SOURCES, LEAD_STATUSES, ROLES

PHONE_RE = re.compile(r"^\+?[0-9 ()\-]{7,20}$")


def check_phone(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    if not PHONE_RE.match(v.strip()):
        raise ValueError("Phone number must contain 7-20 digits and may include +, spaces, dashes or parentheses")
    return v.strip()


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth / users ----------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: Literal[ROLES] = "sales"  # type: ignore[valid-type]


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Literal[ROLES] | None = None  # type: ignore[valid-type]
    is_active: bool | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------- Leads ----------
class LeadBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    company: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=120)
    requirement: str | None = Field(default=None, max_length=2000)
    budget: float | None = Field(default=None, ge=0, le=1e12)
    message: str | None = Field(default=None, max_length=5000)
    source: Literal[LEAD_SOURCES] = "Website"  # type: ignore[valid-type]

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        return check_phone(v)

    @field_validator("name", "company", "location", "requirement", "message")
    @classmethod
    def strip_text(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class LeadCreate(LeadBase):
    run_ai: bool = True
    allow_duplicate: bool = False


class PublicInquiry(LeadBase):
    email: EmailStr
    source: Literal[LEAD_SOURCES] = "Website"  # type: ignore[valid-type]
    website: str | None = Field(default=None, description="Honeypot field; must be empty")


class LeadUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    company: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=120)
    requirement: str | None = Field(default=None, max_length=2000)
    service_category: str | None = Field(default=None, max_length=80)
    budget: float | None = Field(default=None, ge=0, le=1e12)
    message: str | None = Field(default=None, max_length=5000)
    source: Literal[LEAD_SOURCES] | None = None  # type: ignore[valid-type]
    owner_id: int | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        return check_phone(v)


class StatusUpdate(BaseModel):
    status: Literal[LEAD_STATUSES]  # type: ignore[valid-type]
    note: str | None = Field(default=None, max_length=1000)


class LeadScoreOut(ORM):
    id: int
    total_score: int
    category: str
    budget_score: int
    intent_score: int
    urgency_score: int
    clarity_score: int
    fit_score: int
    explanation: list
    extraction: dict | None
    method: str
    created_at: datetime


class LeadOut(ORM):
    id: int
    name: str
    email: str | None
    phone: str | None
    company: str | None
    location: str | None
    requirement: str | None
    service_category: str | None
    budget: float | None
    message: str | None
    source: str
    status: str
    score: int | None
    category: str | None
    intent: str | None
    urgency: str | None
    sentiment: str | None
    missing_info: list | None
    ai_summary: str | None
    owner_id: int | None
    last_contacted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LeadListOut(BaseModel):
    items: list[LeadOut]
    total: int
    page: int
    page_size: int


class InteractionCreate(BaseModel):
    type: Literal["note", "call", "email", "meeting"] = "note"
    summary: str = Field(min_length=1, max_length=4000)


class InteractionOut(ORM):
    id: int
    lead_id: int
    user_id: int | None
    type: str
    summary: str
    details: dict | None
    created_at: datetime


# ---------- Follow-ups ----------
class FollowUpCreate(BaseModel):
    lead_id: int
    title: str = Field(min_length=2, max_length=200)
    type: Literal["email", "call", "meeting", "task"] = "email"
    notes: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    assigned_to_id: int | None = None


class FollowUpUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    type: Literal["email", "call", "meeting", "task"] | None = None
    notes: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    status: Literal["pending", "completed", "cancelled"] | None = None


class FollowUpOut(ORM):
    id: int
    lead_id: int
    lead_name: str | None = None
    lead_category: str | None = None
    title: str
    type: str
    notes: str | None
    due_date: date
    status: str
    is_overdue: bool = False
    completed_at: datetime | None
    created_at: datetime


# ---------- Emails ----------
class EmailGenerateRequest(BaseModel):
    lead_id: int
    purpose: Literal["follow_up", "info_request", "proposal"] = "follow_up"
    instructions: str | None = Field(default=None, max_length=1000)


class EmailDraftUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=2, max_length=255)
    body: str | None = Field(default=None, min_length=2, max_length=10000)


class EmailSendRequest(BaseModel):
    confirm: bool = Field(description="Must be true: explicit salesperson confirmation before sending")


class EmailDraftOut(ORM):
    id: int
    lead_id: int
    lead_name: str | None = None
    lead_email: str | None = None
    subject: str
    body: str
    purpose: str
    status: str
    generated_by: str
    sent_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------- Knowledge base ----------
class DocumentOut(ORM):
    id: int
    filename: str
    content_type: str
    doc_type: str
    size_bytes: int
    status: str
    error: str | None
    chunk_count: int
    created_at: datetime


class RAGQuery(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=10)


class RAGSource(BaseModel):
    document_id: int
    filename: str
    chunk_index: int
    page: int | None
    score: float
    excerpt: str


class RAGAnswer(BaseModel):
    answer: str
    found: bool
    sources: list[RAGSource]
    method: str


# ---------- Assistant ----------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)
    lead_id: int | None = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    data: dict | None = None
    pending_action: dict | None = None
    method: str


class ConfirmActionRequest(BaseModel):
    action_token: str
    confirm: bool


# ---------- Workflow ----------
class QualifyRequest(BaseModel):
    """Run the LangGraph workflow on raw inquiry text (AI Qualification page)."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    location: str | None = Field(default=None, max_length=120)
    budget: float | None = Field(default=None, ge=0)
    requirement: str | None = Field(default=None, max_length=2000)
    message: str = Field(min_length=5, max_length=5000)
    source: Literal[LEAD_SOURCES] = "Manual"  # type: ignore[valid-type]
    allow_duplicate: bool = False

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        return check_phone(v)


class CompanySettings(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    services: list[dict]
    service_areas: list[str]
    currency: str = Field(default="USD", max_length=8)
    auto_generate_followups: bool = True
