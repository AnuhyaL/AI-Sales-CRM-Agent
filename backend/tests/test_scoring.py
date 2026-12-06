from app.services.company import DEFAULT_COMPANY
from app.services.extraction import LeadExtraction, analyze_lead, ground_extraction, parse_budget
from app.services.scoring import categorize, score_lead

SERVICES = DEFAULT_COMPANY["services"]


def test_categories_boundaries():
    assert categorize(100) == "Hot" and categorize(80) == "Hot"
    assert categorize(79) == "Warm" and categorize(50) == "Warm"
    assert categorize(49) == "Cold" and categorize(0) == "Cold"


def test_perfect_lead_scores_100():
    fields = {"budget": 50000, "service_category": "Web Development", "intent": "high", "urgency": "high",
              "requirement": "E-commerce website with payment gateway and admin panel for our store",
              "location": "Austin"}
    r = score_lead(fields, DEFAULT_COMPANY)
    assert (r.budget_score, r.intent_score, r.urgency_score, r.clarity_score, r.fit_score) == (25, 25, 20, 15, 15)
    assert r.total == 100 and r.category == "Hot"
    assert len(r.explanation) == 5 and all("reason" in e for e in r.explanation)


def test_missing_information_scores_zero_not_invented():
    r = score_lead({"intent": "unknown", "urgency": "unknown"}, DEFAULT_COMPANY)
    assert r.total == 0 and r.category == "Cold"


def test_budget_below_minimum_partial_points():
    base = {"service_category": "Mobile App Development", "intent": "medium", "urgency": "medium",
            "requirement": "Flutter app", "location": "Seattle"}
    assert score_lead({**base, "budget": 20000}, DEFAULT_COMPANY).budget_score == 15  # 67% of $30k minimum
    assert score_lead({**base, "budget": 5000}, DEFAULT_COMPANY).budget_score == 5


def test_location_outside_service_area():
    r = score_lead({"service_category": "Web Development", "location": "London"}, DEFAULT_COMPANY)
    assert r.fit_score == 8


def test_parse_budget_usd_formats():
    assert parse_budget("Our budget is $50,000") == 50000
    assert parse_budget("around 25k for this") == 25000
    assert parse_budget("we can spend 1.2 million") == 1200000
    assert parse_budget("budget of 40000 USD") == 40000
    assert parse_budget("call (512) 555-0100 about 12 stores") is None


def test_heuristic_extraction_word_boundaries():
    out = analyze_lead({"message": "We need a design refresh via email marketing campaign"}, SERVICES, use_llm=False)
    # 'design' must not trigger 'sign' (high intent); 'email' must not match 'ai'
    assert out["fields"]["intent"] == "medium"
    assert out["fields"]["service_category"] == "Digital Marketing"


def test_form_fields_override_extraction_and_missing_info():
    out = analyze_lead({"requirement": "Android app for deliveries", "message": "need it asap, send a quote",
                        "location": "Denver", "budget": None, "email": "a@b.com"}, SERVICES, use_llm=False)
    f = out["fields"]
    assert f["location"] == "Denver" and f["service_category"] == "Mobile App Development"
    assert f["urgency"] == "high" and f["intent"] == "high"
    assert "budget" in f["missing_info"] and "phone" in f["missing_info"]


def test_grounding_drops_hallucinated_values():
    text = "We want a website for our bakery soon."
    hallucinated = LeadExtraction(location="Chicago", budget=30000, service_category="Quantum Computing",
                                  purchase_intent="high", urgency="medium", timeline="in 3 weeks")
    g = ground_extraction(hallucinated, text, SERVICES)
    assert g.location is None and g.budget is None and g.timeline is None
    assert g.service_category == "Web Development"
