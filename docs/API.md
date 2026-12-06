# API Reference

Base URL: `http://localhost:8000` · Interactive docs (Swagger): **`/docs`** · ReDoc: `/redoc` · OpenAPI JSON: `/openapi.json`

All endpoints except `POST /api/auth/login`, `GET /api/health` and `POST /api/public/inquiries` require
`Authorization: Bearer <token>`.

**Roles:** `admin` (everything), `manager` (delete leads, manage knowledge base), `sales` (modify own or unassigned leads).
**Rate-limited (AI):** endpoints marked ⚡ are limited per user (`AI_RATE_LIMIT` per `AI_RATE_WINDOW_SECONDS`, 429 + `Retry-After` when exceeded).
**Errors:** `{"detail": "message"}`. Validation errors return 422 with `detail` plus a field-level `errors` array.

## Authentication & users
| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/login` | `{email, password}` → `{access_token, user}`. Brute-force limited (10/min per IP). |
| GET | `/api/auth/me` | Current user |
| POST | `/api/auth/change-password` | `{current_password, new_password}` |
| GET | `/api/users` | List team members |
| POST | `/api/users` | *admin* — create user `{email, full_name, password, role}` |
| PATCH | `/api/users/{id}` | *admin* — change role / activate / deactivate |

## Leads (CRM)
| Method | Path | Description |
|---|---|---|
| GET | `/api/leads` | Search & filter: `q, category, status, source, location, service, owner_id, sort (created_at\|score\|name\|budget), order, page, page_size` |
| POST | `/api/leads` | Create lead. `run_ai: true` runs the LangGraph workflow. 409 with `detail.duplicates` when email/phone exists, unless `allow_duplicate: true` |
| GET | `/api/leads/{id}` | Profile + score history, interactions, follow-ups, email drafts |
| PATCH | `/api/leads/{id}` | Edit customer information (duplicate-checked) |
| PATCH | `/api/leads/{id}/status` | `{status, note?}`, logged to interaction history |
| DELETE | `/api/leads/{id}?confirm=true` | *admin/manager*, requires `confirm=true` |
| POST | `/api/leads/{id}/qualify` ⚡ | Re-run AI qualification + scoring |
| GET | `/api/leads/{id}/scores` | Score history with per-criterion explanations |
| POST | `/api/leads/{id}/interactions` | Log note / call / email / meeting |
| GET | `/api/leads/meta` | Statuses, categories, sources, known locations |
| GET | `/api/leads/check-duplicate?email=&phone=` | Duplicate lookup (phone matched on last 10 digits) |
| GET | `/api/leads/export` | CSV export (same filters as list) |

## AI agent (LangGraph)
| Method | Path | Description |
|---|---|---|
| POST | `/api/agent/qualify` ⚡ | Run the 8-node workflow on a raw inquiry; returns status, score, extraction, trace, draft id |
| POST | `/api/agent/preview` ⚡ | Extraction + scoring only, nothing saved |
| GET | `/api/agent/graph` | Nodes and conditional edges |
| GET | `/api/agent/runs` | Recent runs grouped from `agent_execution_logs` |
| GET | `/api/agent/recent-scores` | Latest score records |
| POST | `/api/public/inquiries` | **Public** website form (IP rate-limited, honeypot `website` field). Never returns scores |

Workflow response statuses: `completed`, `awaiting_approval`, `duplicate`, `invalid`, `failed`.

## Sales assistant
| Method | Path | Description |
|---|---|---|
| POST | `/api/assistant/chat` ⚡ | `{message, session_id?, lead_id?}` → `{reply, data, pending_action, method}` |
| POST | `/api/assistant/confirm` | `{action_token, confirm}` executes or cancels a proposed action (single-use, 10-minute expiry, user-bound) |
| GET | `/api/assistant/history?session_id=` | Conversation history |

## Follow-ups
| Method | Path | Description |
|---|---|---|
| GET | `/api/follow-ups?view=all\|overdue\|today\|upcoming\|completed&lead_id=&mine=` | List tasks |
| GET | `/api/follow-ups/summary` | Counts: overdue, today, this week, pending |
| GET | `/api/follow-ups/suggest-date?lead_id=` | Suggested due date (Hot +1, Warm +3, Cold +7 business days) |
| POST | `/api/follow-ups` | Create (due date defaults to suggestion) |
| PATCH | `/api/follow-ups/{id}` | Update / reschedule / complete (completion is logged as an interaction) |
| DELETE | `/api/follow-ups/{id}?confirm=true` | Delete |

## Email automation
| Method | Path | Description |
|---|---|---|
| GET | `/api/emails?status=&lead_id=` | Drafts (`pending_approval`, `approved`, `sent`, `rejected`) |
| POST | `/api/emails/generate` ⚡ | `{lead_id, purpose: follow_up\|info_request\|proposal, instructions?}` |
| PATCH | `/api/emails/{id}` | Edit subject/body (resets to `pending_approval`) |
| POST | `/api/emails/{id}/approve` | Salesperson approval |
| POST | `/api/emails/{id}/reject` | Reject draft |
| POST | `/api/emails/{id}/send` | `{confirm: true}`. Only approved drafts; SMTP or simulated |
| DELETE | `/api/emails/{id}?confirm=true` | Delete draft |

## Knowledge base (RAG)
| Method | Path | Description |
|---|---|---|
| GET | `/api/knowledge/documents` | Indexed documents |
| POST | `/api/knowledge/documents` | *admin/manager* multipart: `file` (pdf/txt/md/csv ≤ 10 MB), `doc_type` (catalog\|brochure\|pricing\|faq\|general). Content-sniffed, SHA-256 de-duplicated |
| DELETE | `/api/knowledge/documents/{id}?confirm=true` | Remove document and its vectors |
| POST | `/api/knowledge/ask` ⚡ | `{question, top_k?}` → `{answer, found, sources[], method}` |
| POST | `/api/knowledge/search` | Raw semantic search results with similarity scores |

## Analytics & settings
| Method | Path | Description |
|---|---|---|
| GET | `/api/analytics/dashboard?months=6` | KPIs, distribution, monthly, funnel, pipeline, sources, services, locations, recent activity, upcoming follow-ups |
| GET | `/api/analytics/score-distribution` | Histogram of lead scores |
| GET | `/api/settings/company` | Services (min budgets, keywords), service areas, automation flags |
| PUT | `/api/settings/company` | *admin* — update scoring configuration |
| GET | `/api/settings/system` | LLM / embeddings / DB / email status (no secrets) |
| GET | `/api/health` | Liveness |

## Example

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"admin@verdanttech.example","password":"Admin@123"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -s -X POST localhost:8000/api/agent/qualify -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Olivia Bennett","email":"olivia@example.com","message":"We need an e-commerce website in Austin. Budget $60,000, approved. Launch within 2 weeks, please send a proposal."}'
```
