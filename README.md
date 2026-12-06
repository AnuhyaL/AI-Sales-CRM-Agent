# AI Sales & CRM Agent

**Intelligent lead qualification and sales automation platform.** It captures inquiries, understands them with an LLM, scores them using transparent rules, keeps the CRM up to date, drafts follow-ups that a salesperson approves, and answers questions from company documents through RAG.

Stack: **React + Vite + Tailwind + Recharts** · **FastAPI + SQLAlchemy + Alembic** · **PostgreSQL** · **LangChain + LangGraph** · **Claude (Anthropic SDK) / Groq / OpenAI-compatible** · **FAISS + fastembed (bge-small)**

---

## Features

| Module | What it does |
|---|---|
| Lead capture | Public website inquiry form (`/inquiry`, rate-limited, honeypot) and manual lead creation by sales reps |
| AI lead understanding | LLM **structured output** (Pydantic schema) extracts requirement, service category, location, budget, intent, urgency, sentiment and missing info. **Grounding** discards any value not present in the customer's text, so the model cannot invent a budget or a city |
| AI qualification & scoring | Deterministic 0–100 engine: Budget 25 · Intent 25 · Urgency 20 · Clarity 15 · Service/location fit 15 → Hot (≥80) / Warm (50–79) / Cold (<50). Every point comes with a written reason, and the LLM never assigns points |
| CRM | Add, edit, delete (role + confirmation), search, filter by category/status/source/location, profiles, interaction timeline, 7 lead statuses, duplicate detection on email and normalised phone, CSV export |
| LangGraph agent | 8 nodes with conditional routing and per-node execution logs (see below) |
| RAG knowledge base | PDF/TXT/MD/CSV upload → text extraction → chunking → embeddings → FAISS → grounded answers with sources. Says *"I couldn't find this information…"* when the documents don't cover the question |
| AI sales assistant | Tool-calling agent over authorised CRM queries. Changing data requires explicit confirmation, and it can't send email or delete anything |
| Follow-ups | Suggested dates (Hot +1, Warm +3, Cold +7 business days), tasks, overdue highlighting, completion logged to history |
| Email automation | AI-personalised drafts go through review, edit, **approve**, and **confirm send** (SMTP or simulated) |
| Analytics | KPIs, distribution, monthly acquisition, funnel, pipeline value, sources, services, score histogram. All computed live from the database |

### LangGraph workflow

```
lead_input ─(invalid)──────────────────────────────────────────┐
   │                                                            │
extract_information ─(error)────────────────────────────────────┤
   │                                                            │
qualify_lead ─(not enough info to score)─┐                      │
   │                                     │                      │
score_lead                               ▼                      │
   └──────────────────────────────► crm_update ─(duplicate)────┤
                                         │                      │
                                generate_followup               │
                                         │ (draft needs sign-off)
                                  human_approval                │
                                         └──────────────► final_response
```

- **Missing information** → the lead is still saved, and the follow-up becomes an *info-request* email asking for exactly the missing fields.
- **Duplicates** (same email or phone) → no new record is created. The inquiry is logged on the existing lead.
- **Human approval** is durable. The run ends with the draft in `pending_approval`, and nothing is sent until a salesperson approves and confirms.
- **Failures** are caught per node, written to `agent_execution_logs`, and routed safely to `final_response`.

### LLM providers

Set `LLM_PROVIDER` in `backend/.env`:

| Provider | Settings |
|---|---|
| **Claude** (recommended) | `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`, `ANTHROPIC_MODEL=claude-opus-5-5` |
| Groq | `LLM_PROVIDER=groq`, `GROQ_API_KEY=...`, `GROQ_MODEL=...` |
| OpenAI-compatible (OpenAI, Gemini, OpenRouter, Ollama) | `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` |

Claude runs on the official `anthropic` SDK. Extraction and emails use schema-constrained structured outputs (`messages.parse` with Pydantic). The assistant uses a native tool-use loop. Server-side refusal fallback is enabled, and a refusal or API error falls back to the deterministic path.

### Works without an API key

With `LLM_PROVIDER=none`, or when no key is set, every feature still works through deterministic fallbacks: heuristic extraction, template emails, a rule-based assistant router, and extractive RAG answers. The UI labels which mode produced each result. Add a Groq key to switch to the LLM.

---

## Project structure

```
backend/
  app/
    main.py              FastAPI app, CORS, logging, error handlers
    config.py            Settings from environment / .env
    models.py            SQLAlchemy models (10 required tables + app_settings)
    schemas.py           Pydantic request/response validation
    security.py          bcrypt, JWT, role checks, rate limiting
    agent/workflow.py    LangGraph 8-node lead workflow
    agent/assistant.py   Tool-calling CRM assistant + confirmation tokens
    services/            extraction, scoring, rag, emails, leads, company, llm
    routers/             auth, leads, follow-ups, emails, knowledge, analytics, ai
    seed.py              Demo users, 32 realistic leads, sample documents
  alembic/               Database migrations
  sample_docs/           Company pricing guide + FAQ for the knowledge base
  tests/                 28 pytest tests (scoring, grounding, workflow routing, API, RAG, security)
frontend/
  src/pages/             Dashboard, Leads, LeadDetail, Qualification, Assistant,
                         FollowUps, Emails, Knowledge, Analytics, Settings, Login, PublicInquiry
  src/components/        UI kit, layout/sidebar, charts, forms
docs/API.md              Endpoint reference
docker-compose.yml       PostgreSQL + API + Nginx-served frontend
```

---

## Local setup

**Requirements:** Python 3.11+, Node 18+. PostgreSQL 14+ is recommended; SQLite works for quick local runs.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then edit: JWT_SECRET, GROQ_API_KEY, DATABASE_URL
```

Database options:
- **PostgreSQL:** `DATABASE_URL=postgresql+psycopg://crm:crm@localhost:5432/crm`. Quickest start: `docker compose up -d db`.
- **SQLite:** delete the `DATABASE_URL` line, and the app uses `backend/crm.db`.

```bash
alembic upgrade head            # create tables
python -m app.seed              # demo users, leads, documents (add --reset to wipe)
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

> The first run downloads the `bge-small-en-v1.5` embedding model (~70 MB) to `backend/.model_cache`. To run offline, set `EMBEDDING_PROVIDER=hash` (lexical only).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

### Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | admin@verdanttech.example | Admin@123 |
| Manager | manager@verdanttech.example | Manager@123 |
| Sales | sales@verdanttech.example | Sales@123 |

The public inquiry form is at http://localhost:5173/inquiry. **Change these passwords before any real deployment.**

---

## Testing

```bash
cd backend
pytest -q                                              # temp SQLite DB, LLM disabled, deterministic
TEST_DATABASE_URL=postgresql+psycopg://... pytest -q   # same suite against PostgreSQL (use an empty DB)
```

The tests cover: score boundaries and criteria, USD budget parsing ($, k, million), word-boundary matching, **hallucination grounding**, every LangGraph routing branch, duplicate detection, role-based delete and confirmation, the email approval gate, overdue follow-ups, RAG found/not-found and upload validation, assistant confirmation tokens (single-use), analytics, the public form honeypot and rate limit, and input validation.

### Benchmarks

```bash
python -m scripts.benchmark          # heuristic mode; add --llm to evaluate with your configured LLM
```
This uses an isolated temp database. Eval data lives in [scripts/eval_data.py](backend/scripts/eval_data.py): 40 hand-labeled inquiries and 30 knowledge-base questions. Results are written to `scripts/benchmark_results.json`.

| Metric (heuristic mode, no LLM key) | Result |
|---|---|
| Field extraction accuracy (service, budget, location, intent, urgency) | 90.0% (budget 100%, location 100%, service 90%, intent 80%, urgency 80%) |
| Hot/Warm/Cold agreement with rubric applied to human labels | 90% exact, 100% within one tier |
| Values invented when the customer didn't state them | 0% |
| Fabricated LLM values rejected by grounding | 100% (160/160) |
| RAG retrieval (bge-small + FAISS) | Hit@1 95%, Hit@3 100%, out-of-scope refused 9/10 by the relevance filter, p50 20 ms |
| Duplicate detection (250 email/phone format variants) | 100% detected, 0% false positives on 100 distinct leads |
| 8-node LangGraph workflow, end to end | p50 311 ms, p95 610 ms (8 GB laptop under load; varies by machine) |
| Test coverage | 28 tests, 78% line coverage (incl. Claude provider via mock transport) |

**Claude mode** (`python -m scripts.benchmark --llm`, `claude-opus-5-5`; latency samples reduced to limit API spend; results in `scripts/benchmark_results_llm.json`):

| Metric | Rule-based | Claude |
|---|---|---|
| Field extraction accuracy | 90.0% | **98.0%** (service 97.5%, budget 100%, location 100%, intent 97.5%, urgency 95%) |
| Hot/Warm/Cold agreement with human labels | 90.0% | **95.0%** (100% within one tier) |
| Values invented when not stated | 0% | **0%** (grounding check on Claude output) |
| Out-of-scope questions refused | 9/10 | **10/10** (filter + grounded "not found" answer) |
| 8-node workflow end to end (incl. extraction + email draft) | ~0.3–0.4 s | p50 6.4 s |
| Assistant chat (tool calling) / RAG answer | ~50 ms | p50 5.8 s / 2.6 s |

### Manual walkthrough
1. **AI Qualification** → click *Hot: e-commerce* → *Run agent & save*. You'll see the trace of all 8 nodes, a 100/100 score with reasons, and a draft email.
2. Run the same sample again. The duplicate route fires and the follow-up and approval nodes are skipped.
3. Try *Missing info* → scoring is skipped, and the agent drafts an info-request email.
4. **Email Automation** → edit → Approve → Send (a confirmation dialog appears).
5. **AI Sales Assistant** → "Show me all qualified leads from Austin", "Which leads need follow-up tomorrow?", "Change status of lead #3 to Negotiation" (asks you to confirm).
6. **Knowledge Base** → "Is the upfront payment refundable?" (answer with sources) vs. "Do you offer blockchain?" (not found when the LLM is enabled).
7. **Settings → Company & scoring** (admin): change a service's minimum budget, then *Re-qualify* a lead to see the score change.

---

## Deployment

### Docker Compose (PostgreSQL + API + frontend)

```bash
cp backend/.env.example backend/.env     # set JWT_SECRET and GROQ_API_KEY
docker compose up --build -d
```
- App: http://localhost:8080 (Nginx serves the SPA and proxies `/api` to FastAPI)
- API: http://localhost:8000/docs
- The backend container runs `alembic upgrade head`, an idempotent seed, then uvicorn.

### Production checklist
- Set `ENVIRONMENT=production` and a long random `JWT_SECRET` (startup fails with the default secret in production).
- Use managed PostgreSQL. Set `CORS_ORIGINS` to your frontend domain.
- Keep API keys **only** in backend environment variables. The frontend never sees them, because all LLM calls happen server-side.
- Configure `SMTP_*` for real email delivery. Without it, sends are simulated and logged.
- Rate limiting is in-memory per process. Run a single worker, or move the limiter to Redis before scaling horizontally. The FAISS index is also per process and is rebuilt from `document_chunks` at startup.
- Remove or change the seeded demo accounts. Skip `python -m app.seed` in the container command if you don't want demo data.
- Frontend on static hosting (Vercel/Netlify): `npm run build` with `VITE_API_URL=https://your-api`. Backend on Render/Railway/Fly/ECS from `backend/Dockerfile`.

---

## Design decisions

- **Scoring is rules, not the LLM.** The LLM only extracts facts, and grounding drops anything unsupported by the text. Scores are reproducible and explainable, and each one is stored in `lead_scores` with its extraction for audit.
- **FAISS over pgvector** keeps the vector layer identical on SQLite and PostgreSQL. Embeddings are persisted in `document_chunks.embedding`, so the index rebuilds without re-embedding. It re-embeds automatically if the embedding model changes.
- **Confirmation tokens** for assistant actions are single-use, user-bound and expire after 10 minutes. Deletes and sends need explicit `confirm=true`.
- **Security:** bcrypt hashing, JWT with role-based authorisation (admin/manager/sales, and sales reps can only modify their own or unassigned leads), Pydantic validation everywhere, upload type/size/content checks with server-generated filenames, SHA-256 duplicate-upload protection, login brute-force limiting, per-user AI rate limits, and a public form honeypot.
