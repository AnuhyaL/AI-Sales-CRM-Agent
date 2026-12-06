"""Reproducible benchmark: extraction accuracy, scoring agreement, grounding, RAG retrieval,
duplicate detection, agent workflow latency and API latency.

Runs against an isolated temporary SQLite database (your CRM data is untouched).
Usage (from backend/):  python -m scripts.benchmark [--llm]
  --llm  use the configured LLM for extraction (default: deterministic heuristic mode)
"""
import os
import statistics
import sys
import tempfile
import time

_tmp = tempfile.mkdtemp(prefix="crm-bench-")
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/bench.db".replace("\\", "/"),
    "UPLOAD_DIR": f"{_tmp}/uploads",
    "AI_RATE_LIMIT": "100000",
    "JWT_SECRET": "benchmark-secret-key-at-least-32-characters",
})
LLM_MODE = "--llm" in sys.argv
# LLM mode bounds the number of paid API calls: all accuracy checks, fewer latency samples
WORKFLOW_RUNS, API_SAMPLES = (10, 5) if LLM_MODE else (40, 30)
if not LLM_MODE:
    os.environ["LLM_PROVIDER"] = "none"

import json  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.agent.workflow import run_lead_workflow  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AgentExecutionLog, Lead, User  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.seed import seed  # noqa: E402
from app.services.company import DEFAULT_COMPANY  # noqa: E402
from app.services.extraction import LeadExtraction, analyze_lead, ground_extraction  # noqa: E402
from app.services.leads import find_duplicates, normalize_phone  # noqa: E402
from app.services.rag import get_embedder, min_score, retrieve  # noqa: E402
from app.services.scoring import score_lead  # noqa: E402
from scripts.eval_data import LEADS, RAG_ANSWERABLE, RAG_UNANSWERABLE  # noqa: E402

SERVICES = DEFAULT_COMPANY["services"]
ALIASES = {"bengaluru": "bangalore", "gurugram": "gurgaon"}
results: dict = {}


def pct(n, d):
    return round(100 * n / d, 1) if d else 0.0


def ptiles(xs):
    xs = sorted(xs)
    return {"p50_ms": round(statistics.median(xs), 1), "p95_ms": round(xs[int(0.95 * (len(xs) - 1))], 1),
            "mean_ms": round(statistics.mean(xs), 1), "n": len(xs)}


def norm_loc(v):
    return ALIASES.get((v or "").lower(), (v or "").lower()) or None


def bench_extraction():
    fields = {"service": 0, "budget": 0, "location": 0, "intent": 0, "urgency": 0}
    cat_exact = cat_near = 0
    false_fills = possible_fills = 0
    order = {"Cold": 0, "Warm": 1, "Hot": 2}
    misses = []
    llm_used = 0
    for msg, service, budget, loc, intent, urgency in LEADS:
        analysis = analyze_lead({"message": msg}, SERVICES, use_llm=LLM_MODE)
        out = analysis["fields"]
        llm_used += analysis["method"] == "llm"
        ok = {
            "service": out["service_category"] == service,
            "budget": (out["budget"] is None and budget is None) or (out["budget"] and budget and abs(out["budget"] - budget) <= 0.01 * budget),
            "location": norm_loc(out["location"]) == norm_loc(loc),
            "intent": out["intent"] == intent,
            "urgency": out["urgency"] == urgency,
        }
        for k, v in ok.items():
            fields[k] += bool(v)
        for pred, gold in ((out["budget"], budget), (out["location"], loc), (out["service_category"], service)):
            if gold is None:
                possible_fills += 1
                false_fills += pred is not None
        gold_fields = {"service_category": service, "budget": budget, "location": loc, "intent": intent,
                       "urgency": urgency, "requirement": msg if service else None}
        g, p = score_lead(gold_fields, DEFAULT_COMPANY).category, score_lead(out, DEFAULT_COMPANY).category
        cat_exact += g == p
        cat_near += abs(order[g] - order[p]) <= 1
        if not all(ok.values()):
            misses.append({"msg": msg[:70], "wrong": [k for k, v in ok.items() if not v]})
    n = len(LEADS)
    results["extraction"] = {
        "eval_inquiries": n,
        "field_accuracy_pct": {k: pct(v, n) for k, v in fields.items()},
        "overall_field_accuracy_pct": pct(sum(fields.values()), n * len(fields)),
        "hot_warm_cold_category_agreement_pct": pct(cat_exact, n),
        "category_within_one_tier_pct": pct(cat_near, n),
        "invented_values_when_not_stated_pct": pct(false_fills, possible_fills),
        "mode": "llm" if LLM_MODE else "heuristic (no LLM key)",
        "llm_extractions_succeeded": llm_used,
        "misses": misses,
    }


def bench_grounding():
    """Inject fabricated LLM outputs (facts absent from the text) and check grounding removes them."""
    injected = removed = 0
    for msg, *_ in LEADS:
        fake = LeadExtraction(location="Atlantis", budget=987654321, service_category="Quantum Teleportation",
                              timeline="in 17 days")
        g = ground_extraction(fake, msg, SERVICES)
        injected += 4
        removed += (g.location is None) + (g.budget != 987654321) + (g.service_category != "Quantum Teleportation") + (g.timeline is None)
    results["grounding"] = {"fabricated_values_injected": injected, "rejected_pct": pct(removed, injected)}


def bench_rag(db):
    seed()  # loads sample documents into the knowledge base (and demo leads)
    from app.services.rag import vector_index
    vector_index.rebuild(db)
    hit1 = hit3 = 0
    lat = []
    for q, phrase in RAG_ANSWERABLE:
        t = time.perf_counter()
        hits = retrieve(db, q, 3)
        lat.append((time.perf_counter() - t) * 1000)
        found = [phrase.lower() in h["content"].lower() for h in hits]
        hit1 += bool(found[:1] and found[0])
        hit3 += any(found)
    thr = min_score()
    answerable_above = sum(1 for q, _ in RAG_ANSWERABLE if (retrieve(db, q, 1) or [{"score": 0}])[0]["score"] >= thr)
    rejected = sum(1 for q in RAG_UNANSWERABLE if (retrieve(db, q, 1) or [{"score": 0}])[0]["score"] < thr)
    results["rag"] = {
        "embedding_model": f"{get_embedder().name}",
        "answerable_questions": len(RAG_ANSWERABLE), "unanswerable_questions": len(RAG_UNANSWERABLE),
        "hit_at_1_pct": pct(hit1, len(RAG_ANSWERABLE)), "hit_at_3_pct": pct(hit3, len(RAG_ANSWERABLE)),
        "answerable_passing_relevance_threshold_pct": pct(answerable_above, len(RAG_ANSWERABLE)),
        "out_of_scope_correctly_refused_pct": pct(rejected, len(RAG_UNANSWERABLE)),
        "retrieval_latency": ptiles(lat),
    }


def bench_duplicates(db):
    base = []
    for i in range(50):
        lead = Lead(name=f"Dup Test {i}", email=f"dup.user{i}@example.com", phone=f"+1 ({200 + i}) 555-{1000 + i:04d}",
                    source="Manual", status="New")
        lead.phone_normalized = normalize_phone(lead.phone)
        db.add(lead)
        base.append(lead)
    db.commit()
    variants = []
    for i, l in enumerate(base):
        area, line = 200 + i, 1000 + i
        variants += [(l.email.upper(), None), (None, f"{area}555{line}"), (None, f"{area}-555-{line}"),
                     (None, f"1-{area}-555-{line}"), (l.email, f"+1 {area}.555.{line}")]
    caught = sum(bool(find_duplicates(db, (e or "").lower() or None, p)) for e, p in variants)
    distinct = [(f"new.person{i}@example.com", f"+1 ({600 + i % 100}) 777-{2000 + i:04d}") for i in range(100)]
    false_pos = sum(bool(find_duplicates(db, e, p)) for e, p in distinct)
    results["duplicate_detection"] = {"duplicate_variants": len(variants), "detected_pct": pct(caught, len(variants)),
                                      "distinct_leads_checked": len(distinct), "false_positive_pct": pct(false_pos, len(distinct))}


def bench_workflow(db):
    admin = db.query(User).filter_by(role="admin").first()
    lat, statuses = [], {}
    for i, (msg, *_rest) in enumerate(LEADS[:WORKFLOW_RUNS]):
        t = time.perf_counter()
        r = run_lead_workflow(db, {"name": f"Bench Lead {i}", "email": f"bench{i}@example.com", "message": msg, "source": "Website"},
                              admin.id, admin.full_name)
        lat.append((time.perf_counter() - t) * 1000)
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    logs = db.query(AgentExecutionLog).count()
    results["agent_workflow"] = {"runs": len(lat), "end_to_end_latency": ptiles(lat), "outcomes": statuses,
                                 "nodes": 8, "execution_logs_written": logs}


def bench_api():
    with TestClient(app) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@verdanttech.example", "password": "Admin@123"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        calls = {
            "GET /api/leads (search+filter)": lambda: c.get("/api/leads?category=Hot&sort=score&q=a", headers=h),
            "GET /api/analytics/dashboard": lambda: c.get("/api/analytics/dashboard", headers=h),
            "POST /api/assistant/chat": lambda: c.post("/api/assistant/chat", headers=h, json={"message": "Show me all hot leads from Austin"}),
            "POST /api/knowledge/ask": lambda: c.post("/api/knowledge/ask", headers=h, json={"question": "What are your payment terms?"}),
            "POST /api/agent/preview": lambda: c.post("/api/agent/preview", headers=h, json={"name": "Bench", "message": LEADS[0][0]}),
        }
        out = {}
        for name, fn in calls.items():
            fn()  # warm-up
            lat = []
            for _ in range(API_SAMPLES):
                t = time.perf_counter()
                r = fn()
                lat.append((time.perf_counter() - t) * 1000)
                assert r.status_code == 200, (name, r.status_code, r.text[:200])
            out[name] = ptiles(lat)
        results["api_latency_in_process"] = out
        results["api_endpoints"] = len([p for p in app.openapi()["paths"]])
        results["api_operations"] = sum(len(v) for v in app.openapi()["paths"].values())
        results["db_leads_in_benchmark"] = c.get("/api/leads", headers=h).json()["total"]


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        bench_extraction()
        bench_grounding()
        bench_rag(db)
        bench_duplicates(db)
        bench_workflow(db)
    bench_api()
    path = os.path.join(os.path.dirname(__file__), "benchmark_results_llm.json" if LLM_MODE else "benchmark_results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    print(json.dumps({k: v for k, v in results.items()}, indent=2, default=str))
    print(f"\nSaved to {path}")


if __name__ == "__main__":
    main()
