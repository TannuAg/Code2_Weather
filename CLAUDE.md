# Weather Copilot

Authenticated web app: user asks a free-text weather question, an LLM extracts intent, real
weather data is fetched, a second LLM call answers grounded strictly in that data. Full spec
lives in `spec.md`; phase-by-phase build history (with every deviation and why) is in
`PROGRESS.md` — read both before making non-trivial changes.

## Locked stack — do not add dependencies/services outside this without asking

- Frontend: React + Vite (`frontend/`)
- Backend: FastAPI, async SQLAlchemy 2.0 (`postgresql+asyncpg://`), Alembic (`backend/`)
- Auth: JWT (`python-jose`) + bcrypt password hashing, no RBAC
- DB: PostgreSQL (via docker-compose, not managed by this repo)
- Cache: Redis (via docker-compose)
- LLM: Google Gemini via `google-genai` SDK, `GEMINI_MODEL` env var (currently
  `gemini-flash-latest` — see "Gemini model" gotcha below before changing this)
- Weather data: WeatherAPI.com

## Running locally

Postgres + Redis are expected to already be running via `docker-compose.yml` (not started by
these commands).

```bash
# backend (port 8001 — port 8000 is occupied by an unrelated process on this machine)
cd backend
source .venv/Scripts/activate
uvicorn app.main:app --port 8001

# frontend (port 5173, Vite default)
cd frontend
npm run dev
```

Backend tests:
```bash
cd backend && source .venv/Scripts/activate && python -m pytest -v
```

## Environment variables (`backend/.env`, `backend/.env.example`)

`DATABASE_URL` (must use `postgresql+asyncpg://` scheme, not plain `postgresql://`),
`REDIS_URL`, `JWT_SECRET`/`JWT_ALGORITHM`/`JWT_EXPIRE_MINUTES`, `GEMINI_API_KEY`/`GEMINI_MODEL`,
`WEATHER_API_KEY`/`WEATHER_API_BASE_URL`, `WEATHER_FORECAST_DAYS`, `CORS_ORIGINS` (comma-separated,
must include the frontend's origin or the browser silently blocks every request).

Frontend: `frontend/.env.local` / `.env.example` — `VITE_API_BASE_URL` (must match the backend's
actual port).

## Testing conventions

- **Live LLM calls cost real quota — use sparingly.** Only test genuine LLM behavior (real
  Gemini calls) where the test's value depends on actual model output. If a test is really
  checking *our* logic (e.g. ambiguous-location handling, range-check, DB persistence), fake the
  Gemini call with `monkeypatch` instead. See `tests/test_query.py` / `tests/test_history.py` for
  the pattern.
- Weather/Redis-touching tests run against the real WeatherAPI.com and real Redis container —
  not mocked — except for tests that specifically simulate a failure path (stale-fallback,
  Redis-down), which monkeypatch only the failure point.
- `tests/conftest.py`'s `client` fixture is **session-scoped** and used as a context manager
  (`with TestClient(app) as c:`). Don't make it function-scoped — TestClient opens one event loop
  for its whole `with` block, and both the DB engine's and Redis client's connection pools bind to
  whichever loop first uses them; a function-scoped fixture recreates that loop per test and
  breaks those pools on the next test that touches them.
- `app/weather/cache.py`'s Redis client lazily rebuilds itself if the running event loop changes
  (harmless in production — one loop for the app's life — but necessary for the test suite).
- `pytest.ini` sets `asyncio_default_fixture_loop_scope = session`; async test functions that
  share module-level async resources (e.g. `app/llm/client.py`'s Gemini client) should use
  `@pytest.mark.asyncio(loop_scope="session")`, not the bare marker.

## Known gotchas

- **Gemini model availability is tied to the API key/project, not just quota.** Both
  `gemini-2.5-flash` and `gemini-2.5-flash-lite` return `404 "no longer available to new users"`
  on the current project regardless of billing status. Before changing `GEMINI_MODEL`, list the
  key's actually-callable models (`client.models.list()`, filter on `generateContent` in
  `supported_actions`) rather than guessing a name.
- `gemini-flash-latest` (the current model) has higher/more variable latency than
  `gemini-2.5-flash` did — `REQUEST_TIMEOUT_MS` in `app/llm/client.py` is 20s, not 10s, and one-off
  `503`/timeout failures on this model are usually transient (retry once before assuming a bug).
- `passlib[bcrypt]==1.7.4` is incompatible with `bcrypt>=4.1`/`5.x` (crashes with a bogus
  "password cannot be longer than 72 bytes"); `bcrypt` is pinned to `4.0.1`.
- CORS must stay configured (`CORS_ORIGINS` in `app/config.py` / `CORSMiddleware` in
  `app/main.py`) — there was a period during development with no CORS middleware at all, which
  silently blocks every frontend request in a real browser (curl/pytest won't catch this; it only
  shows up as a browser preflight failure).
- `/api/query` persists **every** attempt to `query_history`, success or failure (whatever stage
  was reached; `error_code` set on failure) — don't reintroduce a path that only writes history on
  success.
- No browser-automation tool is available in this environment — UI changes are verified via
  `npm run build`, the Vite dev server compiling without error, and curl against the running
  backend; actual interactive/visual verification needs a human in a real browser.
