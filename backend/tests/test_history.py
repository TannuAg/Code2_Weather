import uuid

from app.routers import query as query_router
from app.schemas.intent import ExtractedIntent


def _auth(client):
    email = f"pytest_history_{uuid.uuid4().hex}@example.com"
    resp = client.post("/auth/register", json={"email": email, "password": "hunter2pass"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_history_requires_auth(client):
    resp = client.get("/api/history")
    assert resp.status_code == 401


def test_history_empty_for_new_user(client):
    headers = _auth(client)
    resp = client.get("/api/history", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["total"] == 0


def test_history_records_successful_query(client, monkeypatch):
    # Persistence plumbing is what's under test here, not Gemini's output --
    # both LLM calls are faked to avoid spending quota unnecessarily.
    async def _fake_extract_intent(question):
        return ExtractedIntent(
            location="Tokyo",
            relative_day_offset=0,
            hour=None,
            question_type="temperature",
            assumed_default_time=False,
        )

    async def _fake_generate_answer(question, weather_data):
        return "It's a pleasant 22C in Tokyo right now."

    monkeypatch.setattr(query_router, "extract_intent", _fake_extract_intent)
    monkeypatch.setattr(query_router, "generate_answer", _fake_generate_answer)

    headers = _auth(client)
    query_resp = client.post("/api/query", json={"question": "What's the weather in Tokyo?"}, headers=headers)
    assert query_resp.status_code == 200

    history_resp = client.get("/api/history", headers=headers)
    assert history_resp.status_code == 200
    body = history_resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["raw_query"] == "What's the weather in Tokyo?"
    assert item["final_answer"] == "It's a pleasant 22C in Tokyo right now."
    assert item["error_code"] is None
    assert item["extracted_intent"]["location"] == "Tokyo"
    assert "temp_c" in item["weather_snapshot"]


def test_history_records_failed_query_with_error_code(client, monkeypatch):
    async def _fake_extract_intent_failure(question):
        raise query_router.AppError("INTENT_EXTRACTION_FAILED", "boom", status_code=422)

    monkeypatch.setattr(query_router, "extract_intent", _fake_extract_intent_failure)

    headers = _auth(client)
    query_resp = client.post("/api/query", json={"question": "gibberish??"}, headers=headers)
    assert query_resp.status_code == 422

    history_resp = client.get("/api/history", headers=headers)
    body = history_resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["error_code"] == "INTENT_EXTRACTION_FAILED"
    assert item["final_answer"] is None
    assert item["extracted_intent"] is None


def test_history_pagination_and_ordering(client, monkeypatch):
    async def _fake_extract_intent(question):
        return ExtractedIntent(
            location="Tokyo", relative_day_offset=0, hour=None, question_type="general", assumed_default_time=True
        )

    async def _fake_generate_answer(question, weather_data):
        return "answer"

    monkeypatch.setattr(query_router, "extract_intent", _fake_extract_intent)
    monkeypatch.setattr(query_router, "generate_answer", _fake_generate_answer)

    headers = _auth(client)
    for i in range(3):
        resp = client.post("/api/query", json={"question": f"question {i}"}, headers=headers)
        assert resp.status_code == 200

    resp = client.get("/api/history", params={"limit": 2, "offset": 0}, headers=headers)
    body = resp.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["items"][0]["raw_query"] == "question 2"
    assert body["items"][1]["raw_query"] == "question 1"

    resp2 = client.get("/api/history", params={"limit": 2, "offset": 2}, headers=headers)
    body2 = resp2.json()
    assert len(body2["items"]) == 1
    assert body2["items"][0]["raw_query"] == "question 0"
