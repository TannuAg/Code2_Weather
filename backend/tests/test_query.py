import uuid

from app.routers import query as query_router
from app.schemas.intent import ExtractedIntent


def _auth_headers(client):
    email = f"pytest_query_{uuid.uuid4().hex}@example.com"
    resp = client.post("/auth/register", json={"email": email, "password": "hunter2pass"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_query_current_weather_happy_path(client):
    headers = _auth_headers(client)
    resp = client.post("/api/query", json={"question": "What's the weather like in Tokyo right now?"}, headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"].strip() != ""
    assert "tokyo" in body["intent"]["location"].lower()
    assert "temp_c" in body["weather_snapshot"]
    assert body["stale"] is False


def test_query_requires_auth(client):
    resp = client.post("/api/query", json={"question": "What's the weather in Tokyo?"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_query_rejects_empty_question(client):
    headers = _auth_headers(client)
    resp = client.post("/api/query", json={"question": "   "}, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "EMPTY_QUESTION"


def test_query_ambiguous_location(client, monkeypatch):
    # Real Gemini extraction of "London" is already covered by
    # test_intent_extraction.py -- what this test actually verifies is our
    # own resolve_location() ambiguity handling, so intent extraction itself
    # is faked to avoid spending LLM quota on a call whose output we'd
    # otherwise just hard-code anyway.
    async def _fake_extract_intent(question):
        return ExtractedIntent(
            location="London", relative_day_offset=0, hour=None, question_type="general", assumed_default_time=True
        )

    monkeypatch.setattr(query_router, "extract_intent", _fake_extract_intent)

    headers = _auth_headers(client)
    resp = client.post("/api/query", json={"question": "What's the weather in London right now?"}, headers=headers)
    assert resp.status_code == 409
    body = resp.json()
    assert body["error"]["code"] == "LOCATION_AMBIGUOUS"
    assert len(body["error"]["details"]["candidates"]) > 1


def test_query_out_of_forecast_range(client, monkeypatch):
    # Same rationale as test_query_ambiguous_location: this exercises our own
    # range-check logic, not Gemini's ability to parse "10 days", so intent
    # extraction is faked to save LLM quota.
    async def _fake_extract_intent(question):
        return ExtractedIntent(
            location="Tokyo", relative_day_offset=10, hour=None, question_type="general", assumed_default_time=False
        )

    monkeypatch.setattr(query_router, "extract_intent", _fake_extract_intent)

    headers = _auth_headers(client)
    resp = client.post(
        "/api/query", json={"question": "What will the weather be like in Tokyo in 10 days?"}, headers=headers
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "OUT_OF_FORECAST_RANGE"
