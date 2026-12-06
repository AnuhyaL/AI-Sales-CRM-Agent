"""Claude provider tests against a mock HTTP transport (no network, no API key needed).

They verify the request bodies the Anthropic SDK sends and drive the app's code paths with
canned Messages API responses.
"""
import json

import anthropic
import httpx2
import pytest

from app.config import get_settings
from app.services import claude, llm

LEAD_JSON = {"requirement": "E-commerce website", "service_category": "Web Development", "location": "Austin",
             "budget": 50000, "purchase_intent": "high", "urgency": "high", "timeline": "within 2 weeks",
             "sentiment": "positive", "summary": "Needs an e-commerce site."}


def message(content, stop_reason="end_turn"):
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10}}


@pytest.fixture
def mock_claude(monkeypatch):
    """Route LLM calls to Claude with a transport that records requests and replays queued responses."""
    sent, queue = [], []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append({"headers": dict(request.headers), "body": json.loads(request.content)})
        return httpx2.Response(200, json=queue.pop(0))

    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "anthropic")
    monkeypatch.setattr(s, "anthropic_api_key", "sk-ant-test")
    client = anthropic.Anthropic(api_key="sk-ant-test", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))
    monkeypatch.setattr(claude, "get_client", lambda: client)
    return sent, queue


def test_structured_extraction_request_and_grounding(mock_claude):
    from app.services.company import DEFAULT_COMPANY
    from app.services.extraction import analyze_lead
    sent, queue = mock_claude
    queue.append(message([{"type": "text", "text": json.dumps(LEAD_JSON)}]))
    text = "We need an e-commerce website in Austin, budget $50,000, within 2 weeks. Please send a quote."
    out = analyze_lead({"message": text}, DEFAULT_COMPANY["services"])
    assert out["method"] == "llm" and out["fields"]["budget"] == 50000 and out["fields"]["location"] == "Austin"

    body, headers = sent[0]["body"], sent[0]["headers"]
    assert body["model"] == "claude-opus-5-5"
    assert body["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in headers["anthropic-beta"]
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in body and "thinking" not in body


def test_grounding_still_applies_to_claude_output(mock_claude):
    from app.services.company import DEFAULT_COMPANY
    from app.services.extraction import analyze_lead
    _, queue = mock_claude
    invented = {**LEAD_JSON, "location": "Chicago", "budget": 90000}  # not in the text
    queue.append(message([{"type": "text", "text": json.dumps(invented)}]))
    out = analyze_lead({"message": "We want a website for our bakery soon."}, DEFAULT_COMPANY["services"])
    assert out["fields"]["location"] is None and out["fields"]["budget"] is None


def test_refusal_falls_back_to_heuristics(mock_claude):
    from app.services.company import DEFAULT_COMPANY
    from app.services.extraction import analyze_lead
    _, queue = mock_claude
    queue.append({**message([], "refusal"), "stop_details": {"type": "refusal", "category": None, "explanation": None}})
    out = analyze_lead({"message": "Need a mobile app asap, budget $40k"}, DEFAULT_COMPANY["services"])
    assert out["method"] == "heuristic"


def test_text_completion(mock_claude):
    _, queue = mock_claude
    queue.append(message([{"type": "text", "text": "Payment terms are 40% upfront [Source 1]."}]))
    assert llm.text_completion("q") == "Payment terms are 40% upfront [Source 1]."


def test_assistant_tool_loop_end_to_end(client, admin, mock_claude):
    sent, queue = mock_claude
    # Turn 1: Claude calls the CRM search tool; turn 2: it answers from the tool result
    queue.append(message([{"type": "tool_use", "id": "toolu_1", "name": "search_leads",
                           "input": {"category": "Hot", "limit": 5}}], "tool_use"))
    queue.append(message([{"type": "text", "text": "You have no hot leads yet."}]))
    r = client.post("/api/assistant/chat", headers=admin, json={"message": "Show me hot leads"}).json()
    assert r["method"] == "llm" and r["reply"] == "You have no hot leads yet." and r["data"]["type"] == "leads"

    first, second = sent[0]["body"], sent[1]["body"]
    assert {t["name"] for t in first["tools"]} >= {"search_leads", "get_follow_ups", "propose_status_update"}
    assert first["output_config"]["effort"] == "medium" and "CRM" in first["system"]
    tool_result = second["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "toolu_1"
    assert json.loads(tool_result["content"])["count"] == 0


def test_status_reports_claude(mock_claude):
    status = llm.llm_status()
    assert status == {"provider": "anthropic", "model": "claude-opus-5-5", "enabled": True, "mode": "llm"}
