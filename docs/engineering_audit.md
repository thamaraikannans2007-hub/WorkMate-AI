# WorkMate AI — Engineering Audit

Final engineering audit of the WorkMate AI HR/IT helpdesk agent: what was
inspected, what was wrong, what changed, what was measured, and what is still
missing. Everything below was executed in this workspace; nothing is estimated.

- **Audit date:** 2026-12-25
- **Scope:** `backend/` (FastAPI, LangGraph agent, MCP server, RAG, voice,
  guardrails, memory, tests), `frontend/` (React + TypeScript), configuration,
  and documentation.
- **Files read directly:** 80 (50 backend, 24 frontend, 6 config/docs), plus
  whole-repository searches for duplicated queries, unused symbols, and
  hardcoded values.
- **Environment:** Windows 11, Python 3.12 (`.venv`), Node 24.16, CPU-only
  inference, Neon PostgreSQL with pgvector reachable, Groq reachable.

---

## 1. Original problems found

### 1.1 Critical — the agent could not answer on Windows

`/api/chat`, `/api/voice/chat`, and the conversation endpoints returned HTTP 503
on every request. Measured response: `503` in 26–445 ms with the body
`{"status":"error","answer":"I can't complete that request right now."}`.

Root cause, found by reproducing the connection directly rather than guessing:

```text
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in
async mode.
```

uvicorn selects `asyncio.ProactorEventLoop` on Windows whenever it is not
running a reload subprocess, and psycopg 3 refuses to open an async connection
on that loop. The LangGraph `AsyncPostgresSaver` therefore never connected, so
conversation memory — and with it the whole agent path — was unavailable. The
failure was masked because `open_conversation_checkpointer()` re-raised a generic
`ConversationStoreUnavailable` with `from None` and logged nothing, so the cause
was invisible in the logs.

### 1.2 Critical — the frontend test suite could not run at all

`npm test` reported `Test Files 5 failed (5), Tests no tests`:

```text
Error: Vitest failed to find the current suite.
 ❯ src/test/setup.ts:5:1   afterEach(() => {
```

Reproduced with a trivial probe test containing only `describe`/`it`, in both
`jsdom` and `node` environments, with and without `setupFiles`. Calling
`describe` threw `TypeError: Cannot read properties of undefined (reading
'config')` even though `typeof describe === "function"`.

Cause: Vitest keys its runner modules by absolute path. On Windows, cmd.exe
reports the working directory with a lowercase drive letter (`c:\...`) while
Vite normalises the same path to uppercase (`C:\...`), so the runner is
instantiated twice and the collector in the test file has no context. Running
the identical command from a shell whose drive letter was uppercase made all 12
tests pass — that comparison is what isolated it.

### 1.3 Duplicated business logic

| Location | Duplication |
| --- | --- |
| `mcp/tools/employee_tools.py`, `leave_tools.py`, `ticket_tools.py` (×2) | Four copies of `select(Employee).where(Employee.employee_number == …)` |
| `agent/nodes.py` | History trimming implemented twice (`trim_conversation_node` and `output_guardrail_node`) with slightly different guards |

### 1.4 Latent defect

`mcp/tools/leave_tools.py` annotated a variable as `Decimal` without importing
`Decimal`. Local variable annotations are not evaluated at runtime, so it never
raised, but it was a real inconsistency for type checking and future edits.

### 1.5 Hardcoded operational values

| Value | Where | Now |
| --- | --- | --- |
| LLM request timeout | none — a hung provider could hold a request indefinitely | `GROQ_TIMEOUT_SECONDS` (default 30) |
| Voice concurrency | unbounded; every request could load/run speech models concurrently | `VOICE_MAX_CONCURRENT_REQUESTS` (default 1) |
| Frontend request timeout | `120_000` literal in `api.ts` | `VITE_API_TIMEOUT_MS` |
| Frontend voice timeout | `180_000` literal in `voiceService.ts` | `VITE_VOICE_TIMEOUT_MS` |
| Dev proxy target | `http://localhost:8000` — did not match the documented backend port | `http://127.0.0.1:8001` |

Business rules (tool round limit, ticket preview TTL, guardrail patterns,
chunk size, similarity threshold) were deliberately **left in code**: they are
domain behaviour, not deployment configuration.

### 1.6 Performance problems

- **No route-level code splitting.** Every page shipped in one 373.89 kB bundle
  (119.03 kB gzip), including pages a user may never open.
- **No render-error containment.** A single page crash blanked the whole app.
- **No bounded retry** for transient read failures; a starting backend showed a
  permanent error until manual refresh.
- **Repeated model load is per process, not per request** — this was already
  correct (MiniLM cached with `lru_cache`, Whisper/Kokoro behind module-level
  locks); it was verified rather than changed.

### 1.7 Missing tests

- No test that a saturated voice service degrades safely.
- No test that a slow LLM call is bounded.
- `pytest.ini` did not configure a temporary directory, so on this machine every
  `tmp_path` fixture failed with `PermissionError` on `%TEMP%` and 19 tests
  errored at setup. The README claimed the file pointed at
  `.pytest-tmp-workmate`; it did not.

### 1.8 Documentation drift

- `docs/architecture.md` still stated "No LLM is called", "five MCP tools"
  (there are six), and "LangGraph integration is planned for Phase 6" while the
  code already shipped the agent, voice, tickets, and frontend.
- README test instructions required hand-built temporary directories.
- The Vite proxy port disagreed with the documented API port.

### 1.9 Audited and deliberately **not** changed

- `backend/app/repositories/employees.py` looks like dead code but is exercised
  by `tests/test_database.py`; it is now also used by the MCP tools instead of
  being test-only.
- `python-dotenv` in `requirements.txt` is redundant (pydantic-settings pulls it
  in) but harmless; removing a transitive pin changes nothing and risks churn.
- `httpx` is required by `fastapi.testclient`; kept.
- `backend/app/voice/voice-demo.html` is a deliberate standalone demo page.
- `backend/policies/` holds only a `.gitkeep`; the live corpus is
  `backend/data/policies/`.

---

## 2. Changes made

### 2.1 Correctness fixes

| File | Change |
| --- | --- |
| `backend/app/run.py` (new) | Windows-safe entry point: starts uvicorn on `asyncio.SelectorEventLoop(selectors.SelectSelector())`, which psycopg supports. Honours `WORKMATE_API_HOST` / `WORKMATE_API_PORT`. |
| `backend/app/memory/checkpointer.py` | Detects an unsupported Proactor loop and logs an actionable message instead of a silent generic failure; logs the exception **type** for connection and setup failures (never the message, so no connection details leak). |
| `backend/app/mcp/tools/leave_tools.py` | Imports `Decimal` (latent annotation defect). |
| `frontend/vite.config.ts` | Dev proxy corrected from port 8000 to the documented 8001. |

### 2.2 Deduplication and code quality

| File | Change |
| --- | --- |
| `backend/app/repositories/employees.py` | Added `get_employee_by_number()` as the single employee-number lookup. |
| `backend/app/mcp/tools/{employee,leave,ticket}_tools.py` | Four duplicated queries replaced with the repository helper; unused `select`/`Employee` imports removed. |
| `backend/app/agent/nodes.py` | Added `_history_removals()`; both trimming sites now call it. |

### 2.3 Configuration (Phase 3)

| File | Change |
| --- | --- |
| `backend/app/config.py` | `groq_timeout_seconds` (1–300, default 30), `voice_max_concurrent_requests` (1–8, default 1) — validated pydantic settings. |
| `backend/app/agent/llm.py` | Enforces the timeout with `asyncio.timeout` around the provider call. |
| `backend/.env.example` | `GROQ_TIMEOUT_SECONDS`, `VOICE_MAX_CONCURRENT_REQUESTS` documented. |
| `frontend/.env.example` | Documents `VITE_API_BASE_URL`, `VITE_API_TIMEOUT_MS`, `VITE_VOICE_TIMEOUT_MS` and states that only public values belong there. |

No secret was moved into source. `backend/.env` (real Neon URL and Groq key) is
matched by `.gitignore`; this workspace has **no git repository** (`git status`
resolves to `C:\Users\KANNAN`, which has zero commits), so no credential has been
committed here. If this tree is ever pushed, rotate the Groq key and the Neon
password first — deleting a value from a working tree does not remove it from
history once it has been committed elsewhere.

### 2.4 Resilience (Phase 8)

| File | Change |
| --- | --- |
| `backend/app/voice/routes.py` | `asyncio.Semaphore(VOICE_MAX_CONCURRENT_REQUESTS)`; when saturated the request fails fast with `503` instead of queueing and exhausting RAM. |
| `frontend/src/services/api.ts` | Timeouts from env; `getWithRetry()` — 2 attempts with 400 ms/800 ms backoff, **GET only**, never for chat or ticket POSTs (those could duplicate side effects). |
| `frontend/src/services/systemService.ts` | Health check uses the retrying read helper. |
| `frontend/src/components/layout/ErrorBoundary.tsx` (new) | Render errors show a reload fallback instead of a blank app; logs the error name and component stack only. |
| `frontend/src/main.tsx` | Wraps the app in the boundary. |

### 2.5 Frontend performance (Phase 7)

| File | Change |
| --- | --- |
| `frontend/src/App.tsx` | Every route is `React.lazy` + `Suspense` with an accessible loading fallback. |

### 2.6 Test infrastructure (Phase 11)

| File | Change |
| --- | --- |
| `frontend/scripts/run-vitest.mjs` (new) | Normalises the Vitest CLI path **and** the working directory drive letter before spawning, so the runner is instantiated once. |
| `frontend/package.json` | `test` / `test:watch` run through the launcher. |
| `backend/pytest.ini` | `--basetemp=.pytest-tmp` (gitignored) so `pytest` works without hand-built temp dirs. |
| `backend/tests/voice/test_voice_routes.py` | New test: saturated voice service returns 503 and never starts work. |
| `backend/tests/agent/test_llm.py` | New test: a slow provider call is bounded and leaks no provider text. |
| `backend/scripts/smoke_api.py` (new) | Live end-to-end smoke test (health, injection, retrieval, ticket PII redaction, cancellation, employee tool turn). Never confirms a ticket. |

---

## 3. Measured results

Method: commands were run in this workspace and the numbers below are copied
from their output. Latencies are single observations on this machine, not
averages, and include cold-start effects where stated.

### 3.1 Test suites

| Suite | Before | After |
| --- | --- | --- |
| Backend (`pytest -q`) | 289 passed, 8 skipped, 0 failed (with manual `--basetemp`) | **291 passed, 8 skipped, 0 failed** (44.6–59.0 s, plain `pytest -q`) |
| Frontend (`npm test`) | 5 files, **0 tests executed** (all suites failed to collect) | **12 passed / 5 files** |
| Type check + build (`npm run build`) | passing | **passing** (`tsc -b` clean, `vite build` 1.41 s) |

The 8 skips are unchanged and are genuine: 6 require
`WORKMATE_MCP_TEST_DATABASE_URL` (an isolated database, deliberately not the
application database) and 2 require `WORKMATE_RUN_LOCAL_VOICE_TESTS=1` after
speech models are downloaded.

### 3.2 Frontend bundle

| Asset | Before | After |
| --- | --- | --- |
| Initial JS | 373.89 kB (gzip 119.03 kB) | **274.63 kB (gzip 87.99 kB)** |
| Initial CSS | 27.05 kB (gzip 6.13 kB) | 27.11 kB (gzip 6.14 kB) |
| Per-route chunks | none | 1.6–9.3 kB each (Leave, Settings, Policy, Dashboard, Voice, Tickets, Chat) |

Reduction: **−99.26 kB (−26.6 %) raw, −31.04 kB (−26.1 %) gzip** of initial
JavaScript. Source: `npm run build` output before and after the `App.tsx` change.

### 3.3 Live API (after the event-loop fix)

`python -m app.run` on `127.0.0.1:8002`, then
`python scripts/smoke_api.py http://127.0.0.1:8002`:

```text
PASS health: status=200 97ms
PASS prompt-injection-rejected: status=422 18ms
PASS policy-retrieval: status=200 results=1 5133ms
PASS ticket-preview-pii-redacted: status=200
     description='My laptop is not working and support keeps emailing
     [EMAIL REDACTED] or calling [PHONE RED...'
PASS ticket-preview-cancelled: status=200 2513ms
PASS employee-agent-turn: status=200 tools=['get_leave_balance'] 24.8s
```

Interpretation, with the caveats stated:

- `/health` is ~100 ms.
- Guardrail rejection is ~5–18 ms and makes **no** LLM or MCP call — the
  rejection happens before either is initialised.
- Policy retrieval is **5.1 s on the first call in a process** (loading the
  MiniLM weights plus Hugging Face metadata requests) and **~1.7 s** on later
  calls in the same process. It returned real rows from Neon pgvector.
- The employee turn is **24.8 s cold**: MCP stdio server spawn, a Groq round
  trip, the tool call, and a second Groq round trip. This is a cold-path number
  and should not be quoted as typical latency.
- Before the fix, the same chat requests returned `503` in 26–445 ms.

### 3.4 Database

- `/api/rag/ingest` → `200`, `documents_processed: 0`, `documents_skipped: 4`,
  `chunks_created: 0` — the SHA-256 skip path and the write transaction both
  work against Neon; unchanged documents were correctly skipped.
- `/api/rag/search` returned real chunk text, filename, category, and similarity
  from pgvector.
- Conversation memory now connects and writes LangGraph checkpoints (chat
  returns a `conversation_id` that is reused on the next turn).

---

## 4. Security review

### 4.1 Controls verified as working

| Control | Evidence |
| --- | --- |
| Prompt-injection rejection before any model/tool call | Live: `422` in 18 ms with the guardrail message; unit tests in `tests/guardrails/` |
| Input validation | Length, control characters, zero-width characters, Unicode NFKC, HTML-entity decoding |
| Output PII/credential redaction | Live: ticket preview returned `[EMAIL REDACTED]` / `[PHONE REDACTED]`; patterns cover email, Indian phone, Aadhaar-like, PAN-like, Luhn-valid cards, DB URLs, bearer/JWT tokens, private keys, known API-key formats |
| Tool-result sanitisation | Tool payloads are redacted and withheld if they contain injection text before reaching the LLM |
| No arbitrary SQL | Tools accept typed arguments only; SQLAlchemy ORM expressions everywhere; no SQL string is built from user input |
| Upload safety | MIME allow-list plus magic-byte signature check; size limit enforced twice (middleware on `content-length` and after reading the stream); path traversal blocked (`_AUDIO_FILENAME` regex + resolved-parent check + symlink rejection) |
| Ticket creation requires explicit confirmation | Conversation-bound preview with a SHA-256 digest of the draft, an expiry window, and a server-generated UUID idempotency key; replay with different fields is rejected |
| Ticket ownership | `DEMO_EMPLOYEE_ID` is the only accepted owner; a user-supplied employee number cannot select the ticket owner |
| Error-message leakage | Validation errors return `{"detail": "The request is invalid."}`; logs record exception **types**, not messages or user text |
| CORS | Explicit origin list from `FRONTEND_ORIGINS`, `allow_credentials=False`, limited methods and headers |
| Conversation isolation | Employee-specific turns are not persisted to conversation memory, so a later turn cannot inherit an employee reference |

### 4.2 Limitation that must not be described as solved

**There is no authentication or authorization.** An employee number in a request
or tool argument selects a record; it does not prove identity. Anyone who can
reach the API can query any employee number through `/api/chat`, and anyone who
obtains a conversation ID can read or delete that thread. No authentication was
invented during this audit, because a fake auth layer would hide the gap without
closing it.

Required production solution:

1. Terminate identity at a real IdP (OIDC/SSO) and issue a short-lived token.
2. Resolve the caller's employee record from the token claims, server-side.
3. Call `authorize_employee_access(requested, authenticated)` (already present in
   `app/guardrails/security.py`) in every MCP employee/ticket tool, and bind the
   conversation thread to that identity.
4. Enforce per-employee row filtering in the repository layer, not only in the
   prompt.
5. Protect `/api/rag/ingest` (an expensive, unauthenticated write path) with an
   admin credential or remove it from public deployment.

Until then the app must stay on localhost / a private network.

### 4.3 Other remaining risks

- Guardrails are deterministic heuristics: paraphrase, encoding, and malicious
  text inside an ingested document can bypass them.
- Rate limiting is absent; `/api/chat` and `/api/rag/search` can be called
  without limit (each chat turn costs LLM tokens and each search costs an
  embedding).
- Retrieved policy text is redacted for PII but is not treated as trusted for
  instruction-following beyond the injection check.
- Voice endpoints expose generated WAVs by random 32-hex ID with no auth; the
  ID is unguessable but the URL is bearer-like.

---

## 5. Known limitations

1. **No authentication/authorization** (see 4.2).
2. **Docker is not configured.** There is no `Dockerfile` or compose file in the
   repository, so no image build was attempted or verified. Adding one is a
   recommendation, not a claim.
3. **Speech models are not installed in the audit environment.** Faster-Whisper
   and Kokoro imports are exercised through mocks; the two opt-in local-model
   tests are skipped. Voice behaviour was verified only through unit tests and
   route tests, not by transcribing real audio here.
4. **The LLM is a remote provider.** Groq requires network access and has usage
   limits; the app is not offline. Failures are converted into a generic
   "temporarily unavailable" answer.
5. **Windows-specific start requirement.** `uvicorn app.main:app` on Windows
   selects the Proactor loop and breaks conversation storage; use
   `python -m app.run`. A startup log now names the cause if the wrong command
   is used.
6. **Cold-start latency is significant** on CPU: ~5 s for the first embedding
   call per process, ~25 s for the first full agent turn.
7. **Demo data only.** The four policy files are explicitly marked
   demonstration text, not company policy. `DEMO_EMPLOYEE_ID` is empty in this
   environment, so ticket creation correctly refuses with
   `identity_unavailable`.
8. **pytest cache warning.** `.pytest_cache` is not writable on this machine; the
   warning is environmental and does not affect results.
9. `backend/.pytest-tmp-workmate` cannot be deleted on this machine (WinError 5);
   `pytest.ini` uses `.pytest-tmp` instead. Both are gitignored.

---

## 6. Prioritized remaining work

### Critical (block any shared or public deployment)

1. Implement real authentication + per-employee authorization and wire
   `authorize_employee_access` into every employee/ticket tool.
2. Put `/api/rag/ingest` behind an admin credential (or disable it in
   deployment) — it is currently an unauthenticated, expensive write endpoint.

### High priority

3. Add rate limiting and request quotas per client/IP on `/api/chat`,
   `/api/voice/chat`, and `/api/rag/search`.
4. Add a `Dockerfile` + compose file and verify the build in an environment that
   has Docker; document it only once it has been run.
5. Add a background cleanup job for expired voice WAVs (currently cleanup runs
   only when a voice route is called).
6. Add integration tests that run against a disposable database in CI
   (`WORKMATE_MCP_TEST_DATABASE_URL`) so the 6 skipped tests execute somewhere.

### Medium priority

7. Cache embeddings for repeated identical questions (the same question is
   re-embedded on every retrieval).
8. Consider an embedding warm-up at startup to remove the ~5 s first-request
   cost.
9. Persist a structured audit trail for ticket creation (who/what/when), once
   identity exists.
10. Split `backend/app/agent/nodes.py` (≈410 lines, five node factories) into
    graph wiring plus node modules if it grows further.
11. Add accessibility regression tests (keyboard navigation, focus order) to the
    frontend suite.

### Optional

12. Replace the `backend/policies/` placeholder directory with a documented
    corpus location or remove it.
13. Pin the frontend lockfile audit (`npm audit`) into CI.
14. Add OpenAPI response examples for `/api/chat` in the docs.

---

## 7. Test inventory

| Kind | Location | Needs |
| --- | --- | --- |
| Unit — guardrails, PII, tools, graph, chunking, audio validation, TTS/STT wrappers | `backend/tests/{guardrails,agent,mcp,voice}` | nothing |
| API — chat, conversations, RAG, health, voice routes | `backend/tests` | nothing (mocked dependencies) |
| Ticket workflow — preview, confirmation, expiry, idempotency, security | `backend/tests/tickets` | in-memory SQLite |
| Integration — database, Neon, Postgres memory | `backend/tests/{test_database.py,mcp/test_neon_integration.py,memory/test_postgres_memory_integration.py}` | `WORKMATE_MCP_TEST_DATABASE_URL` (skipped here) |
| Opt-in local models | `backend/tests/voice/test_local_models.py` | downloaded models + `WORKMATE_RUN_LOCAL_VOICE_TESTS=1` (skipped here) |
| End-to-end live | `backend/scripts/smoke_api.py` | running API + Neon + Groq (executed here) |
| Frontend — pages, services, interactions | `frontend/src/**/*.test.tsx` | nothing (services mocked) |

No test was deleted, skipped, or weakened to obtain a green result. The two new
tests were added to cover new behaviour.
