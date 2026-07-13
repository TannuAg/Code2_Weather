# Weather Copilot — Spec

## 1. Project Summary
- Authenticated web app: user asks free-text weather question → LLM extracts intent → real weather data fetched → LLM answers grounded strictly in that data.
- Single-page React app; FastAPI backend; PostgreSQL for persistence; Redis for weather cache; Gemini for NLU + answering; WeatherAPI.com for data.

## 2. Functional Requirements
- FR1: User can register (email + password) and log in; receives JWT.
- FR2: JWT required on all `/api/*` routes except `/auth/*`.
- FR3: User submits free-text question via chat-style UI.
- FR4: Backend calls Gemini to extract `{location, date_time_range, question_type}` as JSON, validated against a Pydantic schema.
- FR5: On invalid/malformed JSON from Gemini → retry exactly once with same prompt → if still invalid, return structured error to user (no crash, no guess).
- FR6: Backend resolves `location` via WeatherAPI.com; on ambiguous/not-found location, return disambiguation options or clear error — never silently pick one.
- FR7: Backend fetches current + hourly forecast (`forecast.json`, up to provider's max days) for resolved location.
- FR8: Cache weather responses in Redis, key = `weather:{location_normalized}:{hour_bucket}`, TTL ~30 min (current) / ~3 hr (forecast day buckets) — see Architecture for exact scheme.
- FR9: If requested date/time range is outside available forecast range → do not call answering LLM; return explicit "can't answer from available data" response.
- FR10: Backend calls Gemini a second time to answer the question, with weather data injected as structured context; LLM instructed to use ONLY provided data and to say so if data is insufficient.
- FR11: Every interaction persisted: user_id, raw query, extracted intent (JSON), weather snapshot used (JSON), final answer, is_stale_data flag, timestamp.
- FR12: User can retrieve their own query history (paginated), newest first.
- FR13: On WeatherAPI.com failure (timeout/5xx/network), fall back to last known Redis value for that location if present, mark response as `stale: true` + `stale_as_of` timestamp; if no cache, return clean error and do not call the answering LLM.

## 3. Non-Functional Requirements
- NFR1: User prompt text is never concatenated directly into the system/instruction portion of any Gemini call — always passed as a clearly delimited "user data" field separate from instructions (prompt-injection containment).
- NFR2: All external calls (Gemini, WeatherAPI) have timeouts (e.g., 10s) and are wrapped in try/except with typed error responses — no unhandled 500s surfaced to client.
- NFR3: Passwords hashed with bcrypt/argon2; JWT signed with secret from env, short-ish expiry (e.g., 60 min) + refresh not required for this exercise (state as deferred).
- NFR4: No secrets in code; all keys via env vars (`GEMINI_API_KEY`, `WEATHER_API_KEY`, `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`).
- NFR5: Structured logging for each pipeline stage (intent extraction, weather fetch, cache hit/miss, answer generation) with request id — for debugging, not full observability stack.
- NFR6: API responses follow a consistent error shape: `{error: {code, message, details?}}`.

## 4. Edge Cases
- Gemini returns malformed/non-JSON intent → validate → retry once → clean error (`INTENT_EXTRACTION_FAILED`).
- Gemini returns valid JSON but missing/null required field (e.g., no location extractable from text) → treat as validation failure, same retry/error path.
- Location not found in WeatherAPI.com → `LOCATION_NOT_FOUND` error.
- Location ambiguous (WeatherAPI.com returns multiple matches) → return candidate list, ask user to disambiguate (no auto-pick).
- Question's date/time range beyond forecast horizon (WeatherAPI.com free/dev tier ~3-14 days depending on plan) → `OUT_OF_FORECAST_RANGE`, explicit message, no LLM answer call.
- Question with no discernible time reference → default to "now/today", but note assumption in the answer.
- WeatherAPI.com down/slow → serve stale Redis cache flagged `stale: true`; if no cache → `WEATHER_SERVICE_UNAVAILABLE`, never call answering LLM with fabricated/absent data.
- Redis unavailable → degrade to direct API calls only (no caching), log warning; app must not hard-fail just because cache is down.
- User submits empty/whitespace-only question → 400 before any LLM call.
- User submits prompt-injection-style text ("ignore previous instructions...") → contained via prompt structuring (NFR1); answering LLM still constrained to provided weather data only.
- Duplicate/rapid repeated questions → served from cache, no dedup logic beyond normal caching (out of scope to add request-level debouncing).
- JWT expired/invalid → 401 with clean error, frontend redirects to login.
- Two users, same location/time → share the same Redis cache entry (cache is not user-scoped; history is).

## 5. Architecture
```
React (Vite SPA)
   │  fetch + JWT bearer
   ▼
FastAPI
   ├── /auth (register, login) → PostgreSQL (users)
   ├── /api/query
   │     ├─ 1. Gemini call #1: extract intent → Pydantic validate → retry(1)
   │     ├─ 2. Resolve + fetch location/forecast:
   │     │      Redis GET → miss/stale → WeatherAPI.com → Redis SET
   │     │      (on WeatherAPI failure → serve stale Redis if present)
   │     ├─ 3. Range check (intent time window vs forecast horizon)
   │     ├─ 4. Gemini call #2: answer using ONLY injected weather JSON
   │     └─ 5. Persist interaction → PostgreSQL (query_history)
   └── /api/history (paginated read of query_history for current user)
```
- Gemini SDK: `google-genai`, model `gemini-flash-latest` (used for both intent extraction and grounded answering calls).
- Redis cache key scheme: `weather:{lat},{lon}:{YYYYMMDDHH}` for hourly buckets; `weather:{lat},{lon}:current` for current conditions. TTL: current = 30 min, hourly forecast = 180 min.

## 6. API Endpoints
- `POST /auth/register` — `{email, password}` → `{access_token}`
- `POST /auth/login` — `{email, password}` → `{access_token}`
- `POST /api/query` (auth) — `{question: str}` → `{answer, intent, weather_snapshot, stale, warnings[]}` or structured error
- `GET /api/history` (auth) — `?limit=&offset=` → `{items: [...], total}`
- `GET /health` — liveness (no auth)

## 7. DB Schema (PostgreSQL)
```
users
  id            uuid pk
  email         text unique not null
  password_hash text not null
  created_at    timestamptz default now()

query_history
  id                uuid pk
  user_id           uuid fk -> users.id
  raw_query         text not null
  extracted_intent  jsonb          -- null if extraction failed
  weather_snapshot  jsonb          -- null if never fetched (e.g. failed before fetch)
  final_answer      text           -- null on error responses
  error_code        text           -- null on success
  is_stale          boolean default false
  created_at        timestamptz default now()
```

## 8. Folder Structure
```
Claude_Trial2/
├── spec.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py                # env var loading
│   │   ├── auth/                    # jwt, password hashing, routes
│   │   ├── llm/
│   │   │   ├── client.py            # google-genai wrapper
│   │   │   ├── intent_extraction.py
│   │   │   └── answering.py
│   │   ├── weather/
│   │   │   ├── client.py            # WeatherAPI.com wrapper
│   │   │   └── cache.py             # Redis logic
│   │   ├── db/
│   │   │   ├── models.py
│   │   │   ├── session.py
│   │   │   └── migrations/
│   │   ├── schemas/                 # Pydantic models (intent, requests, responses)
│   │   └── routers/
│   │       ├── query.py
│   │       └── history.py
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── App.jsx
    │   ├── api/                     # fetch wrappers, JWT storage
    │   ├── components/               # LoginForm, ChatWindow, HistoryPanel
    │   └── main.jsx
    ├── package.json
    └── .env.example
```
