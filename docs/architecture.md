# WorkMate AI architecture

WorkMate AI is an HR and IT helpdesk agent: a FastAPI backend that runs a
LangGraph conversation agent, a local stdio MCP tool server, a pgvector RAG
pipeline, local speech models, and a separate React frontend.

Everything runs against **one** database — Neon PostgreSQL with pgvector. There
is no second datastore, no message broker, and no vector service.

```mermaid
flowchart LR
    Browser[React frontend] -->|HTTP, CORS allow-list| API[FastAPI]
    VoiceDemo[Backend /voice-demo page] --> API

    API --> Chat[POST /api/chat]
    API --> Convos["/api/conversations (create, read, delete)"]
    API --> Rag["/api/rag (ingest, search)"]
    API --> Voice["/api/voice (chat, audio)"]

    Chat --> Guard1[Input guardrail]
    Guard1 --> Ticket[Ticket workflow node]
    Ticket --> Graph[LangGraph agent]
    Graph --> Groq[Groq ChatGroq]
    Graph --> MCPClient[MCP client over stdio]
    Graph --> Guard2[Output redaction]

    Convos --> Saver[AsyncPostgresSaver]
    MCPClient --> MCPServer[FastMCP stdio server]
    MCPServer --> Tools[6 typed tools]
    Tools --> Repo[Repositories and ORM models]
    Tools --> RagSearch[RAG retrieval]
    RagSearch --> MiniLM[Cached MiniLM, CPU]
    Repo --> Neon[(Neon PostgreSQL + pgvector)]
    RagSearch --> Neon
    Saver --> Neon

    Voice --> Whisper[Faster-Whisper STT]
    Whisper --> Chat
    Chat --> Kokoro[Kokoro TTS]
```

---

## 1. Backend architecture

```text
backend/app/
  main.py            FastAPI app, CORS, upload-size middleware, /health, /voice-demo
  run.py             Windows-safe entry point (selector event loop)
  config.py          pydantic-settings Settings (validated env)
  agent/             LangGraph state, nodes, routing, LLM, MCP client, tools, tickets
  mcp/               FastMCP server, session helper, schemas, 6 tools
  rag/               loader, chunker, embeddings, ingestion, retrieval, router
  voice/             STT, TTS, audio validation, pipeline, routes, demo page
  guardrails/        input guardrail, topic classifier, PII redaction, authz helper
  memory/            checkpointer lifecycle, conversation service helpers
  db/                engine/session factory, schema initialisation and migrations
  models/            SQLAlchemy ORM models
  repositories/      shared query helpers
  evaluation/, scripts/, tests/
```

Design rules the code follows:

- **Request-scoped resources.** Each chat request opens its own MCP stdio
  connection and its own checkpointer context, and closes both in `finally`.
- **Models load once per process.** MiniLM is cached with `lru_cache`; Whisper
  and Kokoro are module-level singletons behind locks.
- **No SQL from user text.** Tools take typed arguments and build ORM queries.
- **Safe errors.** Routers log exception types and return generic messages;
  provider and database details never reach the client.

### Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness (`{"status": "healthy", "application": ...}`) |
| `POST` | `/api/chat` | One conversation turn through the graph |
| `POST` | `/api/conversations` | Create an empty thread |
| `GET` | `/api/conversations/{id}` | User/assistant history (tool messages omitted) |
| `DELETE` | `/api/conversations/{id}` | Delete a thread |
| `POST` | `/api/rag/ingest` | Ingest the configured policy directory |
| `POST` | `/api/rag/search` | Retrieval only, no LLM |
| `POST` | `/api/voice/chat` | Audio in, transcript + answer + WAV URL out |
| `GET` | `/api/voice/audio/{id}` | Fetch a generated WAV (expires) |
| `GET` | `/voice-demo` | Standalone backend-served voice demo page |

### Startup on Windows

`python -m app.run` (from `backend/`). A bare `uvicorn app.main:app` selects
`ProactorEventLoop` on Windows, which psycopg cannot use, so conversation
storage fails. `app/run.py` starts uvicorn on a selector loop; on other platforms
it is a plain `asyncio.run(server.serve())`.

---

## 2. LangGraph workflow

State is `AgentState` (`app/agent/state.py`), a `TypedDict` with an
`add_messages` reducer for `messages` plus typed fields for the question,
employee reference, allowed/selected tools, tool results, sources, ticket draft,
and error markers.

```mermaid
flowchart TD
    START --> input_guardrail
    input_guardrail -->|rejected| output_guardrail
    input_guardrail -->|allowed| trim_history
    trim_history --> ticket_workflow
    ticket_workflow -->|handled deterministically| output_guardrail
    ticket_workflow -->|not a ticket turn| question_classification
    question_classification -->|error| output_guardrail
    question_classification --> agent_response
    agent_response --> tool_decision
    tool_decision -->|tool calls selected| mcp_tool_execution
    mcp_tool_execution --> agent_response
    tool_decision -->|no tool calls| output_guardrail
    output_guardrail --> END
```

Guarantees:

- **Bounded loops.** `MAX_TOOL_ROUNDS = 2`; exceeding it ends the turn with a
  safe message instead of another model call.
- **Bounded context.** `trim_history` and the output node drop the oldest
  messages beyond `MEMORY_MAX_MESSAGES`.
- **Narrow tool exposure.** `classify_tools()` derives at most a few tool schemas
  from the question, and the model's requested calls are re-validated against
  that allow-list before execution.
- **Re-validation before tools.** Arguments are normalised and checked against
  the current question (employee number, ticket number, policy question).
- **Every failure has an answer.** LLM configuration, provider, MCP connection,
  tool and validation failures each set `error` plus a user-facing sentence.
- **Redaction at both ends.** The question is redacted before it is stored in
  memory; model output, tool payloads and the final answer are redacted.

Employee-specific turns are intentionally **not** checkpointed, so a later turn
cannot inherit an employee reference from history.

---

## 3. MCP communication

`app/agent/mcp_client.py` spawns the server as a subprocess:

```text
command = sys.executable
args    = ["-m", "app.mcp.server"]
cwd     = backend/
transport = stdio (JSON-RPC over stdin/stdout)
```

- One connection per chat request, closed in `finally`.
- `list_tools()` filters the server's tools against the client's allow-list
  (`MCP_TOOL_NAMES`), so a new server tool is not silently exposed to the model.
- `call_tool()` rejects unknown names before sending anything, converts
  `isError` responses into `MCPToolError`, prefers `structuredContent`, and falls
  back to parsing text content as JSON.
- Tool schemas are converted to OpenAI function format with a strict
  `{"type": "object"}` guard.

Tools (6): `get_employee_details`, `get_leave_balance`, `get_employee_tickets`,
`get_ticket_details`, `create_ticket`, `search_policy_documents`. Each opens a
short-lived SQLAlchemy session (`app/mcp/database.py`), uses
`repositories.employees.get_employee_by_number()` for employee lookups, and
returns a typed pydantic result with `found`, data, `error`, and `message`
fields. The server is local-only and never mounted on FastAPI.

---

## 4. RAG pipeline

```mermaid
flowchart LR
    Dir[POLICY_DOCUMENTS_DIR] --> Loader[PyMuPDF / UTF-8 text]
    Loader --> Chunker["~2000 chars, 400 overlap"]
    Chunker --> Embed[MiniLM, 384-d, normalized]
    Embed --> Upsert["SHA-256 diff, replace changed chunks"]
    Upsert --> PG[(documents, document_chunks + HNSW)]
    Q[Question] --> Embed2[MiniLM]
    Embed2 --> KNN["cosine distance, top-k, threshold"]
    KNN --> PG
    KNN --> Sources["chunk text + filename + category + page"]
```

- **Chunking** (`rag/text_chunker.py`) packs whole sentences to ~2,000 characters
  with ~400 characters of overlap and splits over-long sentences safely.
- **Embeddings** (`rag/embeddings.py`) validate type, emptiness, batch size, the
  384-dimension contract, finiteness and zero-length vectors, then re-normalise.
- **Ingestion** (`rag/ingestion.py`) hashes file bytes, skips unchanged files,
  replaces chunks for changed files in one transaction, and derives the HR/IT
  category from the path, rejecting ambiguous names rather than guessing.
- **Retrieval** (`rag/retrieval.py`, `rag/repository.py`) orders by pgvector
  cosine distance, filters by `RAG_SIMILARITY_THRESHOLD`, returns at most
  `RAG_TOP_K` chunks, and drops rows whose category is not HR or IT.
- **No fabrication path.** An empty result set is returned as "No relevant policy
  information was found"; the system prompt forbids substituting a different
  policy.

---

## 5. Database structure

Neon PostgreSQL with the `vector` extension. `app/db/init_db.py` creates the
extension, the tables, and idempotent additive migrations (safe to re-run).

| Table | Columns | Notes |
| --- | --- | --- |
| `employees` | `id`, `employee_number` (unique), `full_name`, `email` (unique), `department`, `designation`, `created_at`, `updated_at` | `designation` added by migration |
| `leave_balances` | `id`, `employee_id` → employees (CASCADE), `leave_type`, `balance_days` NUMERIC(6,2), timestamps | unique (`employee_id`, `leave_type`) |
| `support_tickets` | `id`, `employee_id` → employees (RESTRICT), `subject`, `category`, `description`, `priority`, `request_key` (unique), `status` default `open`, timestamps | `request_key` is the idempotency key |
| `documents` | `id`, `filename`, `category` (CHECK HR/IT or NULL), `uploaded_at`, `file_hash` (unique), `title`, `source`, timestamps | SHA-256 skip logic |
| `document_chunks` | `id`, `document_id` → documents (CASCADE), `chunk_text`, `embedding` vector(384), `chunk_index`, `metadata` JSONB, `created_at` | unique (`document_id`, `chunk_index`); HNSW `vector_cosine_ops` index |

LangGraph adds its own checkpoint tables in the same database through
`AsyncPostgresSaver.setup()`.

Connection handling: one SQLAlchemy engine created lazily and cached
(`pool_pre_ping=True`, `hide_parameters=True`), a cached `sessionmaker`, and a
FastAPI dependency that yields a session per request. The MCP tools use the same
factory through a context manager.

---

## 6. Voice pipeline

```mermaid
flowchart LR
    Mic[Browser MediaRecorder] --> Upload["POST /api/voice/chat"]
    Upload --> Size["content-length limit + stream limit"]
    Size --> Validate["MIME allow-list + magic bytes"]
    Validate --> Semaphore["bounded concurrency slot"]
    Semaphore --> STT["Faster-Whisper (cached, int8, CPU)"]
    STT --> Guard[Input guardrail]
    Guard --> Agent[run_conversation]
    Agent --> Redact[Output redaction]
    Redact --> TTS["Kokoro (cached, CPU)"]
    TTS --> WAV["media/voice/{uuid}.wav, 30 min expiry"]
```

- Models are loaded once per process; inference is serialised by a lock and the
  whole request is bounded by `VOICE_MAX_CONCURRENT_REQUESTS`. Above that limit
  the endpoint answers `503` immediately rather than queueing.
- Voice input goes through the **same** `process_question` guardrail and the same
  `run_conversation` graph as text, and the answer is redacted **before** TTS.
- Generated WAVs are written atomically (temp file + `os.replace`), served only
  for a 32-hex ID, rejected if the resolved parent is not the storage root or the
  path is a symlink, and deleted once expired.
- CPU only: `VOICE_STT_DEVICE=cpu`, `VOICE_STT_COMPUTE_TYPE=int8`. No GPU claim is
  made or implied.

---

## 7. Ticket creation workflow

Deterministic node (`agent/ticket_workflow.py`) that runs **before** the LLM:

1. Detect a ticket request (explicit "create a ticket" or a first-person issue
   report). Troubleshooting questions stay in the policy flow.
2. Refuse if an employee number appears in the message or request field — a
   user-supplied number cannot establish ticket ownership.
3. Collect the missing pieces: category (HR/IT) and a description (≤1,000 chars)
   that contains a real issue signal.
4. Build a draft stored in the LangGraph checkpoint: `conversation_id`,
   `request_key` (server-generated UUID), category, redacted description,
   priority, `created_at`, and a SHA-256 `preview_hash`.
5. Show the preview and accept only a short explicit confirmation
   (`yes, create it`) or a cancellation (`cancel`).
6. On confirmation, re-validate the draft (conversation binding, expiry
   `TICKET_CONFIRMATION_EXPIRY_MINUTES`, digest match), then call the MCP
   `create_ticket` tool with `DEMO_EMPLOYEE_ID`.
7. `create_ticket` re-validates, rejects injection, redacts PII, enforces the
   configured identity, and uses `request_key` for idempotency: a replay with the
   same fields returns the original ticket; a mismatched replay is rejected.

Failure modes are explicit (`identity_unavailable`, `unauthorized_employee`,
`invalid_input`, `idempotency_conflict`, `database_unavailable`) and the preview
survives a failed attempt so the user can retry.

---

## 8. Frontend architecture

```text
frontend/src/
  App.tsx            lazy routes + Suspense
  main.tsx           ErrorBoundary > BrowserRouter > ConversationProvider
  components/
    layout/          AppShell (responsive sidebar), ErrorBoundary
    ui/              PageHeader, CapabilityNotice, SourceList
    chat/            TicketPreviewPanel
  context/           ConversationContext (sessionStorage-backed thread id)
  pages/             Dashboard, Chat, Voice, Leave, Tickets, Policy, Settings
  services/          api (axios, timeouts, GET retry), chat, policy, system, ticket, voice
  types/             API response types
  test/              setup, renderPage helper
```

- **State:** React local state plus one small context for the conversation ID.
  No global store, no data-fetching library.
- **Routing:** every page is `React.lazy`, so the initial bundle carries only the
  shell; each route loads on demand.
- **Networking:** one axios instance. Timeouts come from `VITE_API_TIMEOUT_MS`
  and `VITE_VOICE_TIMEOUT_MS`. `getWithRetry()` retries **GET only** (2 attempts,
  400/800 ms) — chat and ticket POSTs are never retried automatically.
- **Failure handling:** every request has a loading state that resolves to a
  result, an error, or a cancellation; buttons are disabled while a request is in
  flight; the error banner is `role="alert"`; a render error is caught by the
  boundary and offers a reload.
- **Honesty in the UI:** pages without backend support (leave summary, ticket
  history, employee profile) show a capability notice instead of inventing
  numbers, and the UI never asks a user to type an employee ID.
- **Accessibility:** labelled controls, `aria-live` regions for async output,
  visible focus styles, keyboard-operable recording and confirmation controls,
  responsive layout down to a 390 px viewport.

Only public values belong in `VITE_*` variables; backend secrets never enter the
bundle.
