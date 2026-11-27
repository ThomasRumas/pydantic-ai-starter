# Front ↔ FastAPI: one chat round trip

**Trigger:** the user presses send in the chat composer (or presses stop). **Outcome:** the streamed
answer, the specialist panels and the token counters reach the browser, and the exchange is saved in
the browser's IndexedDB. **Reader:** a developer changing the chat protocol or the UI.
**Last verified:** 2026-11-27.

Scope: everything the browser and the backend exchange over HTTP and one WebSocket. The agent-internal
flow is in [orchestrator-delegation.md](./orchestrator-delegation.md); the process layout is in
[c4.md](../architecture/c4.md).

The transport is the **Vercel AI SDK data-stream protocol** (`pydantic_ai.ui.vercel_ai`, SDK version
6) over one HTTP response — not a hand-rolled SSE contract. The browser side is `ai` v7 + `@ai-sdk/vue`
`Chat` with `DefaultChatTransport` pointed at `${VITE_API_URL}/api/chat` (dev default
`http://localhost:8000`). In the Docker image the bundle is built with an empty `VITE_API_URL`, so the
same endpoints become relative `/api/...` and the API process serves the built SPA at `/`
(`StaticFiles`, `presentation/http/app.py`) — one origin, no CORS entry, no proxy.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Browser as Browser Vue SPA
    participant SDK as AI SDK Chat + Pinia
    participant API as FastAPI /api
    participant Orch as orchestrator_agent
    participant LLM as LLM provider
    participant Spec as Specialist pipeline
    participant Web as ddgs / SearXNG / Crawl4AI

    Browser->>API: GET /api/models-info
    API-->>Browser: models, active_model, max_upload_bytes
    User->>SDK: prompt text plus optional file parts
    SDK->>API: POST /api/chat with x-session-id and body id messages trigger model agent_models
    API->>API: GuardChatUploads checks every base64 data-URI file part
    API->>API: PrepareChatAgent resolves settings, validates the model choice, builds the agents
    API->>Orch: run the message history through DelegationVercelAIAdapter
    Orch->>LLM: chat completion with the orchestrator instructions and its four tools
    LLM-->>Orch: text deltas, reasoning, tool-call parts
    Orch->>Spec: tool call web_research or shopping or travel
    Spec->>Web: search and page reads
    Spec-->>Orch: structured JSON payload from tool_payloads
    Orch--)SDK: data-delegated-specialist transient chunk for that invocation
    SDK->>SDK: specialist panel state updated from the event
    API-->>SDK: text deltas, tool parts, then finish
    API--)SDK: data-session-metrics
    SDK->>Browser: completed exchange persisted in IndexedDB
    opt stop pressed, page closed, or network lost
        SDK->>API: response aborted
        API->>API: DelegationBroker.close marks every active invocation cancelled
        API->>LLM: SDK stream teardown aborts the upstream provider request
    end
```

## Steps

1. `GET /api/models-info` on mount (`frontend/src/components/chat/ChatPanel.vue`) gives the model
   picker, the context size used for the ratio bar, and which media kinds may be uploaded.
2. `POST /api/chat` carries `x-session-id` (correlates the log feed and the server-side token counters)
   and `{id, messages, trigger, messageId, model, agent_models}`. `cleanOutgoingChatHistory` strips the
   SDK-6 `reasoning` fields Pydantic AI does not accept, and `agent_models` is the administration
   screen's per-agent model choice.
3. `GuardChatUploads` (`backend/src/application/uploads.py`) rejects a file part whose decoded bytes
   exceed `MAX_UPLOAD_BYTES` **before** the SDK adapter parses the body; the adapter still validates
   the payload shape itself.
4. `PrepareChatAgent` (`backend/src/application/chat.py`) resolves one `AgentSettings` per role, checks
   the requested model against the catalog discovered at startup, and builds the orchestrator with a
   `DelegationBroker` attached to `request.state`.
5. The stream carries SDK chunks (text deltas, reasoning, tool call/output parts) **plus** two custom
   data parts: `data-delegated-specialist` (transient, one lifecycle per specialist invocation, merged
   by `_merge_stream` in `backend/src/presentation/http/streaming/vercel.py`) and
   `data-session-metrics` (session token totals, emitted on completion).
6. The browser parses the delegated events with a strict validator
   (`parseDelegatedSpecialistEvent`) and drives one panel per invocation
   (`applyDelegatedSpecialistEvent`); finished `shopping` / `web_research` / `travel` /
   `ask_user_questions` tool parts are kept in history because the model needs them to resolve
   "the second one".

## Other surfaces on the same API

```mermaid
sequenceDiagram
    participant UI as Logs and Administration screens
    participant API as FastAPI /api
    participant Hub as LogHub

    UI->>API: WS /api/logs/ws
    API->>Hub: subscribe(history)
    Hub--)UI: recent history then live entries (JSON lines with seq, level, session_id, agent)
    UI->>UI: reconnect with backoff 500, 1s, 2s, 5s, 10s
    UI->>API: GET /api/agents
    API-->>UI: per-agent provider, default model and available models
```

`GET /health` is mounted at the root, outside the versioned `/api` prefix, for probes. CORS is limited
to `CORS_ORIGINS` with methods `GET, POST, OPTIONS`. The log feed is **not authenticated**: run it
locally only.

## Errors and edge cases

- Oversized upload → `FileTooLargeError` → 4xx from `backend/src/presentation/http/errors.py`.
- Unknown or unavailable model selection → `InvalidModelSelectionError`; provider catalog failure →
  `ModelCatalogError`. Both are mapped at the HTTP boundary, not raised from the agent.
- Client abort → the finally path in `vercel.py` runs inside a fresh task because Starlette re-injects
  cancellation, so the upstream provider request is really aborted (otherwise the run keeps streaming
  and burns tokens). The UI marks its live panels `cancelled` with `closeDelegatedSpecialists`.
- A malformed log frame is skipped: the feed keeps streaming rather than closing the socket.
