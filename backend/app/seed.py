"""Seed demo users, realistic leads (scored by the real scoring engine) and knowledge-base documents.

Usage:  python -m app.seed            (skips if data already exists)
        python -m app.seed --reset    (wipes all CRM data first)
"""
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, func, select

from app.database import SessionLocal
from app.models import (
    AgentExecutionLog, AppSetting, Conversation, Document, EmailDraft, FollowUpTask, Interaction, Lead, LeadScore, User,
)
from app.security import hash_password
from app.services.company import get_company_config
from app.services.emails import template_email
from app.services.extraction import analyze_lead
from app.services.leads import apply_qualification, log_interaction, normalize_phone
from app.services.rag import ingest_document, vector_index
from app.services.scoring import score_lead

USERS = [
    ("admin@verdanttech.example", "Aarav Mehta", "admin", "Admin@123"),
    ("manager@verdanttech.example", "Priya Nair", "manager", "Manager@123"),
    ("sales@verdanttech.example", "Rohan Kulkarni", "sales", "Sales@123"),
]

# (name, company, location, requirement, budget, message, source)
LEADS = [
    ("Emily Carter", "Lone Star Realty", "Austin", "Real estate listing website with property search and lead forms", 35000,
     "We are ready to start immediately and need a quote this week. Budget approved.", "Website"),
    ("Michael Chen", "FreshCart Grocers", "San Francisco", "E-commerce website for our grocery chain with payment gateway", 60000,
     "Looking to launch within 2 weeks before the holiday season. Please send a proposal.", "Referral"),
    ("Sarah Johnson", "Bayview Clinics", "Seattle", "Mobile app for patient appointment booking on android and ios", 45000,
     "Interested in building this in the next 2-3 months. Would like to understand the process.", "LinkedIn"),
    ("David Miller", "Summit Capital", "New York", "Salesforce CRM implementation for 20 member sales team", 30000,
     "Our current spreadsheets are a problem. Need this urgently, can we get started next week?", "Trade Show"),
    ("Jessica Martinez", "BrightPath Academy", "Houston", "AI chatbot for student admissions queries on our website", 25000,
     "We want to automate FAQs. Planning to finalize vendor next month.", "Website"),
    ("Ryan Thompson", None, "Omaha", "Just exploring options for a personal blog", 2000,
     "Just exploring, no rush. Maybe next year.", "Website"),
    ("Ashley Robinson", "Harbor Home Goods", "Portland", "Social media marketing and SEO for home decor brand", 2500,
     "Curious about pricing for digital marketing.", "Email Campaign"),
    ("Daniel Kim", "RouteWise Logistics", "Dallas", "Cloud migration of our logistics platform to AWS with kubernetes", 90000,
     "Budget approved, want to proceed asap. Please share a proposal and contract.", "Referral"),
    ("Megan Walker", "Smokehouse Kitchen", "Austin", "Google ads campaign and SEO", 6000,
     "Would like to improve online orders. Looking for a partner within a month.", "Website"),
    ("Brandon Lewis", "Lewis Engineering", "Tulsa", "Website redesign", None,
     "Need a new website.", "Cold Call"),
    ("Lauren Hall", "StyleLoop", "New York", "React Native mobile app for fashion e-commerce", 70000,
     "Excited to work together! We need the app live in 6 weeks. Send me a quote.", "LinkedIn"),
    ("Kevin Allen", "MedSecure", "Boston", "HubSpot CRM setup and lead management automation", 20000,
     "Interested in CRM. Timeline is this quarter.", "Trade Show"),
    ("Rachel Young", "Sunbelt Travel", "Houston", "Travel booking web portal", 18000,
     "We need a booking portal. Planning for next quarter.", "Website"),
    ("Justin King", "King Textiles", "Charlotte", "ERP integration chatbot", 10000,
     "Not sure if we need it, just checking.", "Email Campaign"),
    ("Amanda Wright", "GreenLeaf Organics", "Denver", "Digital marketing campaign for product launch", 12000,
     "Launch is next month, need help with campaign and branding urgently.", "Referral"),
    ("Tyler Scott", "BuildRight Construction", "Chicago", "Customer portal web application for project tracking", 80000,
     "We have approved budget and want to start immediately. Looking to hire you.", "Referral"),
    ("Stephanie Green", "TalentBridge HR", "Seattle", "AI virtual assistant for HR queries integrated with our HRIS", 40000,
     "Interested in an AI assistant. Would like to see a demo in the next few weeks.", "LinkedIn"),
    ("Jason Adams", "PrintWorks", "Austin", "Landing page for print services", 3000,
     "Need a simple landing page, budget is tight.", "Website"),
    ("Nicole Baker", "Baker & Co", "Atlanta", "Azure cloud migration and devops setup", 50000,
     "Looking for a cloud partner in the next 2-3 months.", "Trade Show"),
    ("Eric Nelson", "QuickBite", "New York", "Food delivery mobile app on flutter", 25000,
     "We want an app like the big players, launching soon. Frustrated with our previous vendor.", "Cold Call"),
    ("Hannah Carter", "EduSpark", "Austin", "Learning management web application", 45000,
     "Ready to sign within 2 weeks if the proposal fits.", "Website"),
    ("Kyle Mitchell", None, "Boise", "Something for my business online", None,
     "Hi, I want something for my shop.", "Website"),
    ("Olivia Perez", "Riverside Medical Center", "Dallas", "Patient support chatbot on SMS with appointment booking", 35000,
     "Need it within a month, please send a quote.", "Referral"),
    ("Brian Roberts", "Roberts Motors", "Kansas City", "Zoho CRM for dealership", 15000,
     "Interested, planning in the next 6 months.", "Email Campaign"),
    ("Samantha Turner", "Coastal Resorts", "Miami", "Website and social media marketing for resort", 22000,
     "Would like to revamp before the season, within a month.", "LinkedIn"),
    ("Patrick Phillips", "Heartland Agro", "Des Moines", "Mobile app for farmers marketplace", 15000,
     "Exploring ideas for an app.", "Website"),
    ("Rebecca Campbell", "Prairie Dairy Co", "Minneapolis", "E-commerce website for dairy subscriptions", 30000,
     "Want to launch next month. Interested in your web development services.", "Referral"),
    ("Jacob Parker", "CodeCraft Labs", "San Francisco", "AI chatbot with LLM for SaaS customer support", 60000,
     "Budget approved, need a proposal asap. We want to proceed this week.", "Trade Show"),
    ("Victoria Evans", "Evans Diagnostics", "Boston", "Lab report portal web application", 28000,
     "Need a portal for patients. Planning in 1-2 months.", "Website"),
    ("Nathan Edwards", "Edwards Freight", "Chicago", "AWS cloud cost optimization and migration", 45000,
     "Interested. Our AWS bills are a problem; would like an assessment soon.", "LinkedIn"),
    ("Grace Collins", "Collins Jewelers", "New York", "SEO and Google ads for jewelry store", 7500,
     "Looking for digital marketing support from next month.", "Website"),
    ("Zachary Stewart", "Stewart Builders", "Austin", "CRM implementation for site sales team", 35000,
     "We want to get started with a CRM within 2 weeks. Send a proposal.", "Referral"),
]

AREA_CODES = {
    "Austin": "512", "San Francisco": "415", "Seattle": "206", "New York": "212", "Houston": "713", "Omaha": "402",
    "Portland": "503", "Dallas": "214", "Tulsa": "918", "Boston": "617", "Charlotte": "704", "Denver": "303",
    "Chicago": "312", "Atlanta": "404", "Boise": "208", "Kansas City": "816", "Miami": "305", "Des Moines": "515",
    "Minneapolis": "612",
}

STATUS_FLOW = ["New", "Contacted", "Qualified", "Proposal Sent", "Negotiation", "Converted"]


def pick_status(category: str, age_days: int, rng: random.Random) -> str:
    if age_days < 7:
        return rng.choice(["New", "New", "Contacted"])
    if category == "Hot":
        return rng.choice(["Qualified", "Proposal Sent", "Negotiation", "Converted", "Converted"])
    if category == "Warm":
        return rng.choice(["Contacted", "Qualified", "Proposal Sent", "Converted", "Lost"])
    return rng.choice(["New", "Contacted", "Lost", "Lost"])


def seed(reset: bool = False) -> None:
    rng = random.Random(42)
    db = SessionLocal()
    try:
        if reset:
            for model in (AgentExecutionLog, Conversation, EmailDraft, FollowUpTask, Interaction, LeadScore, Lead, Document,
                          AppSetting):
                db.execute(delete(model))
            db.commit()

        users = {}
        for email, name, role, pwd in USERS:
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                user = User(email=email, full_name=name, role=role, hashed_password=hash_password(pwd))
                db.add(user)
            users[role] = user
        db.commit()

        if db.scalar(select(func.count(Lead.id))):
            print("Leads already present; skipping lead seed (use --reset to reseed).")
        else:
            seed_leads(db, users, rng)

        seed_documents(db, users["admin"])
        vector_index.rebuild(db)
        print("Seed complete. Logins:")
        for email, _, role, pwd in USERS:
            print(f"  {role:8s} {email} / {pwd}")
    finally:
        db.close()


def seed_leads(db, users, rng):
    company = get_company_config(db)
    now = datetime.now(timezone.utc)
    today = date.today()
    owners = [users["sales"], users["manager"], None]
    for idx, (name, comp, loc, req, budget, msg, source) in enumerate(LEADS):
        age = rng.randint(0, 175) if idx >= 6 else rng.randint(0, 5)
        created = now - timedelta(days=age, hours=rng.randint(0, 23))
        first, last = name.lower().split()[0], name.lower().split()[-1]
        domain = (comp or "gmail").lower().replace(" ", "").replace("&", "and")[:18] + (".com" if comp else ".com")
        phone = f"+1 ({AREA_CODES.get(loc, '512')}) 555-01{idx:02d}"  # 555-01xx is reserved for fictional use
        lead = Lead(name=name, email=f"{first}.{last}@{domain}", phone=phone, phone_normalized=normalize_phone(phone),
                    company=comp, location=loc, requirement=req, budget=budget, message=msg, source=source,
                    owner_id=(owners[idx % 3].id if owners[idx % 3] else None), created_at=created, updated_at=created)
        db.add(lead)
        db.flush()
        log_interaction(db, lead.id, "system", f"Lead created from {source}", None).created_at = created

        analysis = analyze_lead({"requirement": req, "message": msg, "location": loc, "budget": budget,
                                 "phone": phone, "email": lead.email}, company["services"], use_llm=False)
        result = score_lead(analysis["fields"], company).to_dict()
        score = apply_qualification(db, lead, analysis, result, None)
        score.created_at = created
        lead.status = pick_status(lead.category, age, rng)
        db.flush()
        for inter in lead.interactions:
            inter.created_at = created

        if lead.status != "New":
            contacted = created + timedelta(days=rng.randint(1, 3))
            lead.last_contacted_at = contacted
            log_interaction(db, lead.id, "call", f"Intro call with {name.split()[0]} — discussed {lead.service_category or 'requirements'}",
                            users["sales"].id).created_at = contacted
        if lead.status in ("Proposal Sent", "Negotiation", "Converted"):
            log_interaction(db, lead.id, "email", "Proposal shared with pricing and timeline", users["manager"].id).created_at = \
                created + timedelta(days=rng.randint(4, 9))
        if lead.status == "Converted":
            log_interaction(db, lead.id, "status_change", "Deal won — contract signed", users["manager"].id).created_at = \
                created + timedelta(days=rng.randint(10, 25))

        if lead.status not in ("Converted", "Lost"):
            offset = {"Hot": rng.randint(-2, 2), "Warm": rng.randint(-1, 5), "Cold": rng.randint(2, 10)}[lead.category]
            db.add(FollowUpTask(lead_id=lead.id, assigned_to_id=lead.owner_id or users["sales"].id,
                                title=f"{'Call' if lead.category == 'Hot' else 'Email'} {name.split()[0]} about {lead.service_category or 'requirements'}",
                                type="call" if lead.category == "Hot" else "email", due_date=today + timedelta(days=offset),
                                notes=("Collect: " + ", ".join(lead.missing_info)) if lead.missing_info else None))
        elif rng.random() < 0.6:
            db.add(FollowUpTask(lead_id=lead.id, assigned_to_id=users["sales"].id, title=f"Check in with {name.split()[0]}",
                                type="email", due_date=today - timedelta(days=rng.randint(5, 30)), status="completed",
                                completed_at=now - timedelta(days=rng.randint(1, 5))))

        if lead.status in ("New", "Contacted") and lead.email and idx % 3 == 0:
            purpose = "info_request" if len(lead.missing_info or []) >= 2 else "follow_up"
            mail = template_email(lead, purpose, company, users["sales"].full_name)
            db.add(EmailDraft(lead_id=lead.id, created_by_id=users["sales"].id, subject=mail.subject, body=mail.body,
                              purpose=purpose, status="pending_approval", generated_by="template"))
    db.commit()
    print(f"Seeded {len(LEADS)} leads.")


def seed_documents(db, admin):
    import hashlib
    from app.config import get_settings
    docs_dir = Path(__file__).resolve().parent.parent / "sample_docs"
    upload_dir = Path(get_settings().upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(docs_dir.glob("*")):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if db.scalar(select(Document).where(Document.sha256 == digest)):
            continue
        stored = upload_dir / f"seed-{path.name}"
        stored.write_bytes(data)
        doc_type = "faq" if "faq" in path.name else "pricing"
        doc = Document(filename=path.name, stored_path=str(stored), content_type="text/plain", doc_type=doc_type,
                       size_bytes=len(data), sha256=digest, status="processing", uploaded_by_id=admin.id)
        db.add(doc)
        db.commit()
        doc = ingest_document(db, doc, data)
        print(f"Ingested {path.name}: {doc.status}, {doc.chunk_count} chunks")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
