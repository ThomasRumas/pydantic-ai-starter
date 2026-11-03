# Backend refactor plan — FastAPI rules (`pydantic-ai-fastapi`)

Rules: `.opencode/rules/fastapi/` (10 checks, run per file by `rules_for`).
Baseline: `9a1e06a` (repo has **no commits at all**; everything is initial state).
Gates: `uv run ty check .`, `uv run ruff check .`, `uv run pytest` (from `AGENTS.md`).

Two things are planned here: the **bug** found while auditing (step 0), then the **rule
conformance** work (steps 1-7, ordered by dependency).

## Findings driving the plan

| # | Finding | Evidence | Rule |
|---|---|---|---|
| F1 | **Bug (fixed in step 0):** the SSE stream leaks `str` chunks onto the client. `ChatService.stream_reply` returns `ChatStream.chunk_events()`, which yields the *event objects* `DataChunk`/`DataModelResponse`/… — not SSE strings — so `StreamingResponse` serialises them as JSON dicts (`json.dumps` on a pydantic model) and sends `{"type":"data-final",...}` instead of `event: ...
data: ...

`. No `event:` frame is ever sent. | `application/chat.py:185` vs `presentation/http/routes/chat.py:62` + `starlite streaming/vercel.py:16` | `streaming/001` |
| F2 | Routers built at import time (`APIRouter()` module-level), no explicit `prefix`/`tags` on `include_router`, 3 routers mounted individually in `bootstrap.py` instead of one composed root | `routes/{agents,chat,model_info}.py`, `bootstrap.py:46-48` | `http-api/003` (check 01) |
| F3 | `response_model` declared **and** return type annotated (`model_info.py:9`, `chat.py:47-52`) | check 03 | `http-api/004` |
| F4 | One flat `schemas.py` for all routers; `agents.py` returns raw `dict[str, list[AgentInfo]]` (unvalidated pydantic models out of the route) | check 03, 04 | `validation-boundaries/001` |
| F5 | Chat route is a fat handler: orchestration (two `agent_builder` branches), payload assembly, and SSE chunk encoding inline; hand-built `DataChunk` literal | `chat.py:24-70` | `http-api/001`, `streaming/001` |
| F6 | SDK types cross the application boundary: `application/chat.py:4` imports `pydantic_ai.capabilities.Hooks`, `:5` imports `Tool`/`RunContext`; `RunTracker.build_hooks()` returns SDK types | check 07 | `architecture/001` |
| F7 | No `Settings` model; `os.getenv("CORS_ORIGINS")` in `app.py:20`, 6 bare `os.getenv` in `bootstrap.py` | check 05, 06 | `configuration-lifecycle/001` |
| F8 | No lifespan (app factory takes none; nothing connects/closes deps) | check 05, 06 | `configuration-lifecycle/001` |
| F9 | No domain error types and no `Exception` handler: any failure leaks a 500 (or a raw pydantic/SDK traceback) to the client | check 02, 05 | `error-handling/001` |
| F10 | `presentation/http/streaming/vercel.py` (infra: SSE wire format) lives under `routes/` and imports `pydantic_ai` types → check 08 treats it as a router file | check 08 | `architecture/002` |
| F11 | No `lifes_context`, no explicit `httpx` client, no startup log line, `tracker_factory` closure in `bootstrap.py` | check 06 | `configuration-lifecycle/001` |
| F12 | No long-lived shared `httpx` client / catalog connection | check 06 | `configuration-lifecycle/001` |
| F13 | Missing test seams: no Hypothesis property tests, mock doubles declared as `Protocol` instead of `X | MockProtocol`, no `tests/support/fakes.py` / `tests/integration/` packages | check 07, 09 | `testing-strategy/002` |
| F14 | Gates not installed: `.opencodereview/checks/` empty, `AGENTS.md` guardtrails do not run the per-stack checks, no `tests/support/gate_failures.py` | check 10 | `testing-strategy/002` |

Out of scope by design: no new endpoints, no OpenAPI docs work, no frontend changes,
no new dependencies.

## Step 0 — Fix the streaming bug (do first, alone)

The fix is one method on the existing `ChatStream`, not a new abstraction: map events to
SSE strings in the place that already owns the wire format.

- [ ] **00** Drop `ChatService.stream_reply` (dead-ish: its only caller wants chunk
      strings). The route already uses `agent.stream() → ChatStream.chunk_events()`.
      *Files:* `application/chat.py`
- [ ] **01** Move the bug fix below into a task in step 3 (it touches the route), so the
      wire-format decision lands with `EventStreamResponse`. *Depends:* none
- [ ] **02** Tests for the current broken shape, so the bug is visible: `tests/unit/
      application/test_chat_stream.py` asserting `chunk_events()` yields event objects
      (documents the wrong contract it has today).

## Step 1 — Domain errors + handlers (F9)

*Depends:* none. *Blocked by:* nothing.
- [ ] **10** `domain/errors.py`: `DomainError` base + the operations' failures
      (`ModelCatalogUnavailable`, `AgentNotFound`, `ModelNotRegistered`, …).
      *Files:* `domain/errors.py` (new)
- [ ] **11** Handlers registered from the factory: per-error `Exception` subclass handler
      returning `JSONResponse` with a `ProblemDetails`-style body; plus the documented
      `RequestValidationError` 422 handler.
      *Files:* `presentation/http/errors.py` (new), `presentation/http/app.py`
- [ ] **12** Tests: integration — domain error → status + payload; SDK/validation failure
      must not reach 500; handler payload is the error model.
      *Files:* `tests/integration/http/test_error_handlers.py`
- **AC-11** every failure path raises a `DomainError` subclass and every registered domain
  error type is handled once, exactly once.
- **AC-12** the 500 path never leaks internals; no `HTTPException` raised for domain failures.
- **EC-13** an unhandled/unregistered domain error type is reported by check 02, not by a 500.

## Step 2 — `Settings` + `.env` (F7)

*Depends:* none. *Blocks:* step 6.
- [ ] **20** `config/settings.py`: pydantic-settings model (`CORS_ORIGINS` as `list[str]`
      via the `json:` convention, `OPENAI_*`, `ARTERLY_*`, `ANTHROPIC_*`), `get_settings()`
      with `lru_cache`.
      *Files:* `config/settings.py` (new), `backend/.env.example` (new)
- [ ] **21** Replace every `os.getenv` with the model: `bootstrap.py:7-12`,
      `app.py:20` (CORS moves out of the factory argument, see step 6).
      *Files:* `bootstrap.py`, `presentation/http/app.py`
- [ ] **22** Hypothesis `Settings` model + `json:` env parsing. *Files:* `tests/unit/config/test_settings.py`
- [ ] **23** Startup config logging, no bare `print` (gate for check 10).
- **AC-24** no `os.getenv` anywhere in `src/`.
- **AC-25** every env var read is a `Settings` field; the field list is covered by the
  `.env.example` file in the same step.

## Step 3 — Router package + composed root router + thin routes (F2, F3, F5, F1)

*Depends:* none (reads/uses step 2 settings only for the chat route's model resolution
later). This is the biggest step; do it before schemas/handlers wiring changes.
- [ ] **30** `presentation/http/api/` package: `routers/` (one per resource),
      `create_api_router()` composing them, and **no** module-level `APIRouter()`. Delete
      the old `presentation/http/routes/` package.
      *Files:* `api/routers/agents.py`, `chat.py`, `model_info.py`, `__init__.py`
- [ ] **31** `include_router(create_api_router(), prefix="/api", tags=["agents|chat|model-info"])`
      with explicit `prefix`/`tags` at the mount. *Files:* `bootstrap.py`
- [ ] **32** `EventStreamResponse` (subclass of `StreamingResponse`, media type
      `text/event-stream`, `init` sets cache headers) + `lifes_context` async generator for
      the `ChatStream`. *Files:* `presentation/http/streaming.py`, `routes/chat.py` (step 0
      fix lands here: the route yields `EventStreamResponse` chunks)
- [ ] **33** Route bodies stay thin: resolve deps + call the use case, return
      `EventStreamResponse` / the boundary response. Remove the two duplicated
      `agent_builder` branches and the inline `DataChunk` literal from `chat.py`.
      *Files:* `api/routers/chat.py`
- [ ] **34** Drop `response_model=` where the return type is annotated
      (`model_info.py:9`, `chat.py` streaming guard via `response_model=EventStreamResponse`
      + explicit `status_code=200`). *Files:* the three routers
- [ ] **35** Route-path test (Hypothesis-generated paths, `app.openapi()`, per-router prefix).
      *Files:* `tests/integration/http/test_routes_paths.py`, `tests/support/properties.py`
- **AC-36** openapi has every path of every router, under the declared prefix.
- **AC-37** the SSE response carries `event:`/`data:` frames; no bare `StreamingResponse(
      media_type="text/event-stream")`; payload events come from the SDK encoder
      (`vercel.ai`), never hand-built.
- **EC-38** a route path that is not covered by the openapi test / an accidental double
  prefix is a test-visible failure.

## Step 4 — Payload boundary models (F4, F3)

*Depends:* step 3.
- [ ] **40** Split `schemas.py` into per-feature modules: `api/schemas/agents.py`
      (`AgentInfo` + `AgentCollectionResponse`), `chat.py` (`ChatRunRequest` command model),
      `model_info.py`, `errors.py` (error payload model).
      *Files:* `api/schemas/*`
- [ ] **41** Wire the boundary: route request → command (`ChatRunRequest`, already built
      manually in the route — delete that construction by taking `ChatRunRequest` as the
      body); route response → domain→wire mapper in the schema module; delete the raw
      `dict[str, list[AgentInfo]]` return. *Files:* routers, `api/schemas/*`
- [ ] **42** Hypothesis round-trip for every boundary model (domain wire ↔ route payload ↔
      wire), one mapper per model pair. *Files:* `tests/unit/api/schemas/*`
- [ ] **43** OpenAPI schema test for the request/response shapes. *Files:* `tests/integration/http/test_openapi_schema.py`
- [ ] **44** Command/request, response and error payload models declared only in `api/schemas/`;
      a route taking or returning a bare `dict`/`BaseModel` is a review failure (check 03).
- **AC-45** every route has a request model and a response model; the response model's field
  list matches the domain type it maps from.
- **AC-46** each domain type in a payload has exactly one wire mapping.
- **EC-47** a missing/renamed payload field breaks the contract test, not the client at runtime.

## Step 5 — SDK boundary: application ports must not mention the SDK (F6, F10)

*Depends:* step 3 (uses the new routers) — and it is the step that makes check 07 pass.
- [ ] **50** Replace `RunTracker` (which leaks `hooks: dict[str, Hooks]`) with a
      framework-free port: `domain/run.py` `RunObserver` protocol +
      `RunRecorder`/`RunOutcome`; application talks only to that.
      *Files:* `domain/run.py` (new), `application/chat.py`, `agent/ports.py`
- [ ] **51** Delete the SDK import from `application/chat.py` (`Hooks`, `Tool`,
      `RunContext`) and from `application/ports.py` (`ModelInfo` is already a plain dataclass —
      keep). `ModelGateway.stream` returns the domain `StreamOption`-free signature; the SDK
      `Agent`/`ModelResponse`/`StreamedContent` types stay in `agent/`.
      *Files:* `application/ports.py`
- [ ] **52** `presentation/http/streaming/vercel.py` → `infrastructure/vercel_stream.py`
      (infra layer, not `routes/`); `routes/chat.py` imports it.
      *Files:* moved file, router
- [ ] **53** Hypothesis: every `ChatService` collaborator is a mock double (one double class
      with `ModelGateway`-compatible async methods, `X | MockProtocol` annotations); SDK
      boundary test: `pydantic_ai` appears only in `agent/`, `infrastructure/`,
      `presentation/http/`. *Files:* `tests/unit/application/test_chat_service.py`,
      `tests/integration/test_architecture.py`
- **AC-54** `pydantic_ai` is imported only by `agent/`, `infrastructure/`, `presentation/`.
- **AC-55** every application collaborator has a `Protocol` port and is exercised through
  one double class in tests.
- **EC-56** an SDK type in an application port signature is a failing architecture test
  (check 07), not a review comment.

## Step 6 — App factory + composition root lifecycle (F8, F11, F12)

*Depends:* steps 1, 2, 3, 4, 5 (router + handlers + settings must exist).
- [ ] **60** `create_app(*, cors_origins: list[str], lifespan: Lifespan[FastAPI] | None = None)`
      — router, handlers, `Config` and OpenAPI metadata registered **inside** the factory;
      `bootstrap.py` must not call `include_router` or `add_middleware`.
      *Files:* `presentation/http/app.py`, `bootstrap.py`
- [ ] **61** `lifes_context` in the route (chat stream) + `create_app(lifes_context=…)` for
      app-scoped resources; long-lived `httpx.AsyncClient` and catalog connection owned by
      the composition root, injected, never built per-request.
      *Files:* `bootstrap.py`, `infrastructure/openai.py`
- [ ] **62** Startup log line + shutdown cleanup of the catalog client (no `print`).
- [ ] **63** `lru_cache` on `get_app()`; no module-level app instance. *Files:* `bootstrap.py`
- [ ] **64** Test seam: the composition root exposes the injection seam the integration tests
      use (in-process ASGI transport). *Files:* `tests/integration/`
- **AC-65** the app factory's only arguments are settings/lifespan/cors; nothing else is
  wired in `bootstrap.py`.
- **AC-66** long-lived resources (httpx client, catalog) are opened exactly once at startup
  and closed at shutdown.
- **EC-67** no lifespan means an unclosed client (test-visible via a fake client's `aclose`).

## Step 7 — Gates + test seams (F13, F14)

*Depends:* all steps (it verifies them). Run last.
- [ ] **70** `.opencodereview/checks/fastapi.sh` (repo root) covering the deterministic
      checks for every stack: `from fastapi import FastAPI` exactly once in `src/`, exactly
      one app instantiation, one `create_api_router` composing all routers, no module-level
      `APIRouter()`, no `@app.get` outside `src/`, `response_model=` not next to an annotated
      return, `StreamingResponse` not with `text/event-stream`, no `HTTPException` in
      routers, no `print`, no `os.getenv` outside the config layer, `pydantic_ai` only in
      the allowed layers. *Files:* `.opencodereview/checks/fastapi.sh`
- [ ] **71** Wire the gate into `AGENTS.md` (`uv run pytest`, `ty`, `ruff`, plus the check
      script), and register `.opencodereview` as an OCR rule source.
- [ ] **72** `tests/support/gate_failures.py` fixture (violating source text) + test that the
      gate fails for each listed violation and passes for the current tree.
      *Files:* `tests/support/gate_failures.py`, `tests/unit/test_fastapi_gate.py`
- [ ] **73** `tests/support/fakes.py` (shared doubles) + `tests/support/properties.py`
      (Hypothesis strategies) + package `__init__.py` for `tests/unit/`, `tests/integration/`,
      `tests/support/`; split the 1299-line `tests/unit/test_vercel_ai.py` into
      `tests/unit/infrastructure/test_stream_translator.py` and `tests/contract/test_vercel_sse.py`.
      *Files:* `tests/**`
- [ ] **74** Mock doubles as `X | MockProtocol`, no `MagicMock`/`Mock` instances, no inline
      `lambda` handlers passed to route calls, `httpx.AsyncClient` + `ASGITransport` (no
      TestClient), every `app.dependency_overrides` key imported from `src/`.
      *Files:* `tests/**`
- **AC-75** all 10 checks of the fastapi stack pass on the tree; the gate script exits 0.
- **AC-76** every check is covered by a test or by the gate script.
- **EC-77** a violation introduced in the tree makes the gate fail (not the review).

## Order & why

| Step | Enables | Why not earlier |
|---|---|---|
| 0 | the bug fix's tests | nothing |
| 1 | error payloads for step 4, handlers for step 6 | domain types needed before wiring |
| 2 | settings for step 6 | no other step needs it |
| 3 | router paths for step 4, 5, 6 | handlers/schema come after paths exist |
| 4 | wire models for step 7 contract tests | routers must exist |
| 5 | port names for step 7 architecture test | routes exist to move the vercel file |
| 6 | final composition root shape | everything it wires must exist |
| 7 | proof | must see the final tree |

Rule checks mapped to steps: 01→3, 02→1, 03→3/4, 04→2, 05→2/6, 06→2/6, 07→5, 08→5, 09→7, 10→7.

## Not doing

- No new framework abjections/base classes; `EventStreamResponse` and `create_api_router` are
  the two named seams the rules ask for, nothing more.
- No `protocol`/`service locator` layer, no repository pattern — the app already has ports
  where it needs them.
- No frontend (`check-vue`) work: the backend rules do not apply to `frontend/`.
