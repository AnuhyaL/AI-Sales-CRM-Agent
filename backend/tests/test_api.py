from datetime import date, timedelta

HOT_LEAD = {
    "name": "Test Customer", "email": "Test.Customer@Example.com", "phone": "+1 (512) 555-0142",
    "location": "Austin", "requirement": "E-commerce website with payment gateway and inventory for our store",
    "budget": 50000, "message": "Budget approved. We want to start immediately, please send a proposal.",
    "source": "Website",
}


def create(client, headers, payload=None, **extra):
    return client.post("/api/leads", json={**(payload or HOT_LEAD), **extra}, headers=headers)


def test_auth_required_and_bad_login(client):
    assert client.get("/api/leads").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@test.io", "password": "wrong"}).status_code == 401


def test_create_lead_runs_langgraph_workflow(client, admin):
    r = create(client, admin)
    assert r.status_code == 201, r.text
    body = r.json()
    lead, wf = body["lead"], body["workflow"]
    assert lead["email"] == "test.customer@example.com"
    assert lead["score"] == 100 and lead["category"] == "Hot"
    assert wf["status"] == "awaiting_approval" and wf["requires_approval"] is True
    assert [s["node"] for s in wf["trace"]] == [
        "lead_input", "extract_information", "qualify_lead", "score_lead", "crm_update",
        "generate_followup", "human_approval", "final_response"]
    detail = client.get(f"/api/leads/{lead['id']}", headers=admin).json()
    assert detail["scores"][0]["total_score"] == 100
    assert detail["email_drafts"][0]["status"] == "pending_approval"
    assert detail["follow_ups"][0]["status"] == "pending"
    runs = client.get("/api/agent/runs", headers=admin).json()
    assert runs[0]["lead_id"] == lead["id"] and len(runs[0]["steps"]) == 8


def test_duplicate_detection_by_email_and_phone(client, admin):
    create(client, admin)
    r = create(client, admin, email="other@example.com")  # same phone, different format below
    assert r.status_code == 409
    r = create(client, admin, email="new@example.com", phone="512-555-0142")
    assert r.status_code == 409 and r.json()["detail"]["duplicates"]
    assert create(client, admin, email="new@example.com", phone="512-555-0142", allow_duplicate=True).status_code == 201


def test_workflow_routes_insufficient_info_and_invalid(client, admin):
    r = client.post("/api/agent/qualify", headers=admin, json={
        "name": "Vague Person", "email": "vague@example.com", "message": "Hello, please call me back."})
    wf = r.json()
    nodes = [s["node"] for s in wf["trace"]]
    assert "score_lead" not in nodes and "crm_update" in nodes  # conditional skip of scoring
    assert wf["score"]["total"] == 0
    draft = client.get(f"/api/emails?lead_id={wf['lead_id']}", headers=admin).json()[0]
    assert draft["purpose"] == "info_request"

    r = client.post("/api/agent/qualify", headers=admin, json={"name": "No Contact", "message": "I need a website"})
    assert r.json()["status"] == "invalid" and [s["node"] for s in r.json()["trace"]] == ["lead_input", "final_response"]


def test_filters_search_and_status_update(client, admin, sales):
    lead = create(client, admin).json()["lead"]
    create(client, admin, payload={"name": "Cold One", "email": "cold@example.com", "location": "London",
                                   "message": "just exploring maybe next year", "source": "Referral"})
    assert client.get("/api/leads?category=Hot", headers=admin).json()["total"] == 1
    assert client.get("/api/leads?source=Referral", headers=admin).json()["items"][0]["name"] == "Cold One"
    assert client.get("/api/leads?q=Test%20Cust", headers=admin).json()["total"] == 1
    assert client.get("/api/leads?location=lond", headers=admin).json()["total"] == 1

    r = client.patch(f"/api/leads/{lead['id']}/status", headers=sales, json={"status": "Qualified", "note": "Good fit"})
    assert r.status_code == 200 and r.json()["status"] == "Qualified"
    history = client.get(f"/api/leads/{lead['id']}", headers=admin).json()["interactions"]
    assert any(i["type"] == "status_change" for i in history)


def test_delete_requires_role_and_confirmation(client, admin, sales):
    lead = create(client, admin).json()["lead"]
    assert client.delete(f"/api/leads/{lead['id']}?confirm=true", headers=sales).status_code == 403
    assert client.delete(f"/api/leads/{lead['id']}", headers=admin).status_code == 400
    assert client.delete(f"/api/leads/{lead['id']}?confirm=true", headers=admin).status_code == 204
    assert client.get(f"/api/leads/{lead['id']}", headers=admin).status_code == 404


def test_email_approval_gate(client, admin):
    lead = create(client, admin).json()["lead"]
    draft = client.post("/api/emails/generate", headers=admin, json={"lead_id": lead["id"], "purpose": "follow_up"}).json()
    assert draft["status"] == "pending_approval"
    assert client.post(f"/api/emails/{draft['id']}/send", headers=admin, json={"confirm": True}).status_code == 400
    assert client.post(f"/api/emails/{draft['id']}/approve", headers=admin).json()["status"] == "approved"
    assert client.post(f"/api/emails/{draft['id']}/send", headers=admin, json={"confirm": False}).status_code == 400
    sent = client.post(f"/api/emails/{draft['id']}/send", headers=admin, json={"confirm": True}).json()
    assert sent["status"] == "sent"
    detail = client.get(f"/api/leads/{lead['id']}", headers=admin).json()
    assert detail["lead"]["status"] == "Contacted"
    assert any(i["type"] == "email" for i in detail["interactions"])


def test_follow_ups_overdue(client, admin):
    lead = create(client, admin).json()["lead"]
    past = (date.today() - timedelta(days=3)).isoformat()
    t = client.post("/api/follow-ups", headers=admin, json={"lead_id": lead["id"], "title": "Call back", "type": "call",
                                                            "due_date": past}).json()
    assert t["is_overdue"] is True
    assert any(x["id"] == t["id"] for x in client.get("/api/follow-ups?view=overdue", headers=admin).json())
    done = client.patch(f"/api/follow-ups/{t['id']}", headers=admin, json={"status": "completed"}).json()
    assert done["status"] == "completed" and done["is_overdue"] is False


def test_rag_upload_answer_and_not_found(client, admin, sales):
    doc = b"Refund policy: The upfront payment is refundable if the project is cancelled before requirement sign-off."
    files = {"file": ("policy.txt", doc, "text/plain")}
    assert client.post("/api/knowledge/documents", headers=sales, files=files, data={"doc_type": "faq"}).status_code == 403
    r = client.post("/api/knowledge/documents", headers=admin, files=files, data={"doc_type": "faq"})
    assert r.status_code == 201 and r.json()["status"] == "ready"
    assert client.post("/api/knowledge/documents", headers=admin, files=files).status_code == 409  # duplicate upload
    bad = {"file": ("evil.exe", b"MZ...", "application/octet-stream")}
    assert client.post("/api/knowledge/documents", headers=admin, files=bad).status_code == 415

    ans = client.post("/api/knowledge/ask", headers=admin, json={"question": "Is the upfront payment refundable?"}).json()
    assert ans["found"] is True and ans["sources"][0]["filename"] == "policy.txt"
    miss = client.post("/api/knowledge/ask", headers=admin, json={"question": "What colour is the office cat?"}).json()
    assert miss["found"] is False and "couldn't find" in miss["answer"]


def test_assistant_queries_and_confirmation(client, admin):
    lead = create(client, admin).json()["lead"]
    r = client.post("/api/assistant/chat", headers=admin, json={"message": "Show me all hot leads"}).json()
    assert "Test Customer" in r["reply"] and r["data"]["type"] == "leads" and r["data"]["rows"][0]["id"] == lead["id"]
    r = client.post("/api/assistant/chat", headers=admin, json={"message": "Show me all qualified leads from Austin"}).json()
    assert "no matching leads" in r["reply"]
    r = client.post("/api/assistant/chat", headers=admin,
                    json={"message": f"Change status of lead #{lead['id']} to Negotiation"}).json()
    assert r["pending_action"] and client.get(f"/api/leads/{lead['id']}", headers=admin).json()["lead"]["status"] == "New"
    ok = client.post("/api/assistant/confirm", headers=admin, json={"action_token": r["pending_action"]["token"], "confirm": True})
    assert ok.json()["ok"] is True
    assert client.get(f"/api/leads/{lead['id']}", headers=admin).json()["lead"]["status"] == "Negotiation"
    # token is single-use
    again = client.post("/api/assistant/confirm", headers=admin, json={"action_token": r["pending_action"]["token"], "confirm": True})
    assert again.json()["ok"] is False


def test_analytics_reflect_database(client, admin):
    create(client, admin)
    k = client.get("/api/analytics/dashboard", headers=admin).json()["kpis"]
    assert k["total_leads"] == 1 and k["hot_leads"] == 1 and k["pipeline_value"] == 50000


def test_public_inquiry_and_rate_limit(client, admin):
    payload = {**HOT_LEAD, "email": "public@example.com", "phone": "+1 (737) 555-0199"}
    r = client.post("/api/public/inquiries", json=payload)
    assert r.status_code == 201 and "score" not in r.json()
    assert client.post("/api/public/inquiries", json={**payload, "website": "spam"}).status_code == 201
    codes = [client.post("/api/public/inquiries", json=payload).status_code for _ in range(400)]
    assert 429 in codes


def test_validation_errors(client, admin):
    r = create(client, admin, email="not-an-email")
    assert r.status_code == 422 and "email" in r.json()["detail"]
    assert create(client, admin, phone="abc").status_code == 422
    assert create(client, admin, budget=-5).status_code == 422
