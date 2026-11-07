# Backend Architecture

Status: **Accepted**

This document defines the target architecture for the Python backend. It is a
decision record and a working agreement for new code and incremental refactors.

## Context

The backend currently mixes several concerns in the same modules:

- `src/config.py` validates TOML, resolves layered configuration, calls an HTTP
  endpoint, and parses provider responses.
- `src/api.py` handles HTTP, loads configuration, resolves agents, manages
  session state, creates agents, and formats metrics.
- `src/delegation_stream.py` contains event validation, delegation state, event
  mapping, queue management, and Vercel stream adaptation.
- Pydantic models such as `LayeredConfig` and `DelegatedSpecialistEvent` contain
  both boundary validation and application rules.
- Pydantic AI agent construction depends directly on configuration and
  observability implementations.

These choices are reasonable for a small starter, but they make business rules
harder to identify, test, and change independently from FastAPI, Pydantic,
HTTPX, and Pydantic AI.

## Decision

Use a **pragmatic layered architecture** with ports only at real external
boundaries. Keep the backend as one deployable modular monolith.

```text
                         +----------------------+
 HTTP / Vercel protocol  |     Presentation     |
 ----------------------> | routes, HTTP schemas |
                         +----------+-----------+
                                    |
                                    v
                         +----------------------+
                         |     Application      |
                         | use cases and ports  |
                         +----------+-----------+
                                    |
                                    v
                         +----------------------+
                         |        Domain        |
                         | rules and value data |
                         +----------------------+
                                    ^
                                    |
                         +----------+-----------+
 TOML / HTTPX / AI SDK   |    Infrastructure    |
 ----------------------> | outbound adapters    |
                         +----------------------+

 bootstrap.py composes presentation, application, and infrastructure.
```

The dependency rule is:

```text
presentation  -> application -> domain
infrastructure -> application -> domain
bootstrap      -> all layers
domain         -> Python standard library only
```

Dependencies point toward policy. Domain and application code must not import
FastAPI, Starlette, HTTPX, Pydantic, Pydantic AI, or pydantic-ai-harness.

This is not strict hexagonal architecture. A protocol is introduced only when
there is a real side effect, more than one useful implementation, or a useful
test seam. Internal functions do not need interfaces merely to satisfy the
diagram.

## Goals

- Make business and application rules visible and framework-independent.
- Use Pydantic for validation and serialization at trust boundaries.
- Keep HTTP endpoints thin and agent construction explicit.
- Make common behavior testable without network calls or model execution.
- Keep dependency direction simple enough to enforce in code review.
- Support gradual migration without a large rewrite or API break.

## Non-goals

- Creating a separate package, service, or repository for every concept.
- Implementing full domain-driven design where no rich domain exists.
- Hiding every Pydantic AI type behind a duplicate internal abstraction.
- Adding repository or unit-of-work patterns before persistence exists.
- Preserving obsolete internal import paths after migration unless an external
  consumer requires them.

## Layer Responsibilities

### Domain

The domain contains stable vocabulary, invariants, and computations that do not
need a framework or an external service.

Use:

- frozen or slotted standard-library dataclasses for internal structured data;
- enums and constrained value objects when invalid states matter;
- plain functions for stateless calculations;
- domain-specific exceptions for violated rules.

Examples for this backend include resolved agent settings, model metadata,
delegation lifecycle data, token usage, and metrics calculations. A concept
belongs here only if it expresses an application rule rather than a wire format.

Domain code must not:

- parse TOML or HTTP payloads;
- know HTTP status codes, headers, requests, or responses;
- instantiate Pydantic AI agents;
- make network or filesystem calls;
- log, trace, or read environment variables directly.

Prefer behavior near data when the behavior protects an invariant. Prefer a
plain function over a class with one stateless method. `HelloWorldService`, for
example, should remain a class only if it gains dependencies or meaningful
state; otherwise `greet(name: str) -> str` is clearer.

### Application

The application layer implements use cases and coordinates domain objects and
external capabilities. It defines transaction and workflow boundaries.

Expected use cases include:

- prepare and run a chat session;
- resolve settings for an agent role;
- discover the provider's model list;
- delegate work to a specialist and account for its usage;
- obtain and reset session metrics.

Application services may depend on small `typing.Protocol` ports defined next
to the use case that owns them. Likely ports are:

- `ConfigSource` for loading raw or validated application settings;
- `ModelCatalog` for querying provider model metadata;
- `AgentFactory` or `SpecialistRunner` where model execution needs a test seam;
- `SessionMetricsStore` if metrics remain shared across requests.

Ports use domain or application types. They do not expose `httpx.Response`,
`pydantic.BaseModel`, `starlette.Request`, or provider payload dictionaries.

Application code must not:

- deserialize transport payloads;
- construct HTTP responses or Vercel data chunks;
- read global configuration or mutable module state;
- instantiate concrete HTTP clients or provider SDKs;
- convert internal objects to JSON.

Use-case names should describe intent, such as `GetModelInfo` or `PrepareChat`,
not implementation, such as `ConfigManager` or `AgentHelper`.

### Infrastructure

Infrastructure implements outbound concerns and framework integration that the
application does not own.

It contains:

- TOML configuration loading and Pydantic input schemas;
- HTTPX model-catalog access and provider-payload schemas;
- Pydantic AI agent, model, tool, capability, and compaction construction;
- Pydantic AI observability hooks;
- process-local implementations of session stores;
- concrete clocks, ID generators, and external clients when injection is
  useful.

Infrastructure adapters translate boundary data immediately:

```text
untrusted TOML/JSON -> Pydantic boundary model -> internal dataclass
internal dataclass  -> provider call or framework configuration
```

Provider-specific failures must be translated into application-recognized
errors at the adapter boundary when the application needs to decide recovery.
Unexpected defects should retain their traceback and must not be converted into
successful fallback responses.

### Presentation

Presentation is the inbound adapter. For this project it is FastAPI plus the
Vercel AI streaming protocol.

It contains:

- the FastAPI application factory and routers;
- request, response, and stream schemas;
- header, query, path, and body validation;
- mapping application errors to HTTP responses;
- conversion of application events and metrics to Vercel data chunks;
- request-scoped streaming queues and protocol lifecycle handling.

Endpoints follow this shape:

```text
validate input -> call one application use case -> map output/error
```

Endpoints should not resolve layered settings, query providers, decide fallback
rules, or contain agent delegation policy. Tight SDK protocol glue may coordinate
presentation and infrastructure adapters, but framework objects must not pass
through domain or application APIs.

### Bootstrap

`bootstrap.py` is the composition root. It is the only place expected to know
most concrete implementations.

It should:

- create long-lived clients and stores;
- construct adapters and application services;
- expose FastAPI dependencies using `Annotated[..., Depends(...)]`;
- create the FastAPI app through `create_app()`;
- manage resource startup and shutdown with the app lifespan.

Avoid hidden service locators. Dependencies should be visible in constructors
or function signatures. Module-level immutable agent definitions are acceptable
when Pydantic AI supports safe reuse; mutable session state is not.

## Pydantic Policy

Pydantic is a boundary tool, not the default object model.

| Data | Preferred representation | Reason |
|---|---|---|
| HTTP request or response | Pydantic model or precise return type | Validate and document public contracts |
| TOML and environment input | Pydantic settings/input model | Input is untrusted |
| Provider JSON payload | Pydantic model or `TypeAdapter` | External schema is untrusted |
| Pydantic AI structured output | Pydantic model | Framework contract requires runtime validation |
| Internal command, result, event | Dataclass, enum, or typed primitive | No repeated runtime validation needed |
| Stateless business operation | Function | Avoid artificial service objects |
| Dependency-bearing workflow | Plain class | Constructor injection and cohesive behavior |

Rules:

1. Boundary Pydantic models contain structural validation only: types, ranges,
   required fields, aliases, and cross-field wire-contract consistency.
2. Business decisions such as configuration inheritance, fallback selection,
   delegation policy, and metrics aggregation live outside Pydantic models.
3. Convert boundary models to internal types once, at the boundary. Do not pass
   Pydantic models through every layer.
4. Do not add methods to a Pydantic model merely for convenience. Serialization
   helpers may remain when they are strictly about the external contract.
5. Use strict validation for public event contracts where coercion could hide a
   producer bug.
6. Never expose secrets in dataclass representations, logs, traces, errors, or
   response models.

For example, the target configuration flow is:

```text
ConfigDocument(BaseModel)
    -> resolve overrides in application service
    -> AgentSettings(frozen dataclass)
    -> Pydantic AI infrastructure adapter
```

`LayeredConfig.resolve()` should therefore become application logic. Likewise,
delegation lifecycle rules should use internal event types; a presentation
schema should validate and serialize their browser representation.

## Target Package Structure

Create packages only as code moves into them. Empty scaffolding is prohibited.

```text
backend/
├── main.py
├── src/
│   ├── bootstrap.py
│   ├── domain/
│   │   ├── agents.py
│   │   ├── delegation.py
│   │   └── metrics.py
│   ├── application/
│   │   ├── chat.py
│   │   ├── configuration.py
│   │   ├── delegation.py
│   │   └── model_info.py
│   ├── infrastructure/
│   │   ├── config/
│   │   │   ├── schemas.py
│   │   │   └── toml_source.py
│   │   ├── model_catalog/
│   │   │   └── httpx_catalog.py
│   │   ├── agents/
│   │   │   ├── common.py
│   │   │   ├── compaction.py
│   │   │   ├── event_mapping.py
│   │   │   ├── orchestrator.py
│   │   │   ├── specialists.py
│   │   │   └── tools.py
│   │   └── observability/
│   │       ├── pydantic_ai_tracker.py
│   │       └── session_store.py
│   └── presentation/
│       └── http/
│           ├── app.py
│           ├── dependencies.py
│           ├── schemas.py
│           ├── routes/
│           │   ├── agents.py
│           │   ├── chat.py
│           │   └── model_info.py
│           └── streaming/
│               └── vercel.py
└── tests/
    ├── unit/
    │   ├── domain/
    │   └── application/
    ├── integration/
    │   └── infrastructure/
    └── contract/
        └── presentation/
```

This tree is directional, not a demand for one file per listed name. Keep
related code together until a module has more than one reason to change.

## Current-to-Target Mapping

| Current code | Target ownership |
|---|---|
| `src/api.py` | Split into HTTP app, routes, schemas, dependencies, and application use cases |
| `src/config.py` Pydantic models | `infrastructure/config/schemas.py` |
| `load_config` | `infrastructure/config/toml_source.py` |
| `LayeredConfig.resolve` | `application/configuration.py` |
| `discover` and payload parsing | `infrastructure/model_catalog/httpx_catalog.py` |
| model catalog listing | `application/model_info.py` |
| `src/agents/*` builders | `infrastructure/agents/*` |
| orchestrator delegation workflow | `application/delegation.py`, leaving SDK registration in infrastructure |
| `DelegatedSpecialistEvent` invariants | internal domain events plus presentation stream schema |
| `DelegationVercelAIAdapter` | `presentation/http/streaming/vercel.py` |
| request-local delegation queue | presentation streaming package |
| metric dataclasses and totals | `domain/metrics.py` |
| Pydantic AI metric hooks | `infrastructure/observability/pydantic_ai_tracker.py` |
| `src/services/hello_world.py` | plain domain/application function unless dependencies emerge |

## Main Flows

### Chat

```text
POST /chat
  -> presentation validates session header and protocol request
  -> chat use case resolves an immutable plan for all agent roles
  -> infrastructure factories create configured Pydantic AI agents
  -> presentation adapter dispatches and streams the run
  -> application delegation policy emits internal specialist events
  -> presentation maps events and session metrics to Vercel chunks
```

The Vercel adapter and Pydantic AI agent may need direct integration because the
third-party protocol requires it. This is an explicit adapter-to-adapter seam,
not permission to expose either framework to application or domain code.

### Model Information

```text
GET /models-info
  -> GetModelInfo use case resolves the orchestrator settings for api_key and base_url
  -> ModelCatalog port lists the configured provider's /models endpoint
  -> the adapter takes context size from meta.n_ctx, else the provider's
     --ctx-size flag, and modalities from architecture, defaulting both
     modality lists to text
  -> presentation maps the list to ModelsInfoResponse
```

The adapter owns provider-shape defaults. HTTPX owns transport failure details.

### Delegation

```text
orchestrator tool call
  -> delegation use case starts invocation and emits start event
  -> specialist port runs and forwards supported events
  -> use case emits complete, failed, or cancelled terminal event
  -> specialist usage is always merged into parent usage
```

Cancellation, failure, and usage accounting are application invariants and must
have direct unit tests.

## State and Concurrency

- Request-specific brokers and queues are created per request and closed in a
  `finally` path.
- Process-wide mutable dictionaries are hidden behind an injected store with a
  documented lifetime and concurrency model.
- Session identifiers are value data after presentation validation; application
  code should not parse HTTP headers.
- If the app later runs across multiple processes or replicas, replace the
  process-local session store adapter without changing use cases.
- Long-lived `httpx.AsyncClient` instances are created and closed by the FastAPI
  lifespan instead of per use-case execution, unless isolation requires a
  short-lived client.

## Error Handling

Define errors at the layer that can explain them:

- domain errors describe invalid domain operations;
- application errors describe failed use cases or unavailable capabilities;
- infrastructure errors retain provider and transport context;
- presentation maps expected application errors to protocol responses.

Catch the narrowest expected exceptions. Do not catch `Exception` to return a
normal fallback unless every unexpected programming defect should deliberately
be hidden. Preserve exception chaining with `raise ... from exc` when
translating errors.

Cancellation is control flow. Always clean up, emit required terminal state,
and re-raise cancellation rather than converting it to a generic failure.

## Testing Strategy

Tests mirror architectural boundaries.

### Unit tests

- Domain tests instantiate dataclasses and call functions directly.
- Application tests use small fakes implementing ports; no FastAPI test client,
  filesystem, HTTPX transport, or real model is involved.
- Use Hypothesis for invariants and broad input spaces, including token totals,
  configuration override combinations, event state transitions, and parser
  normalization.
- Use example-based tests for specific workflow scenarios and regressions.

### Integration tests

- TOML adapters use temporary files.
- HTTP adapters use `httpx.MockTransport` or an injected mock client.
- Pydantic AI adapters use `TestModel` or `FunctionModel` through
  `agent.override()`; tests never call a paid or external model.
- Observability hooks are tested against framework events at the adapter level.

### Contract tests

- FastAPI routes verify status, headers, response schemas, and streaming chunks.
- Pydantic boundary models verify accepted and rejected external payloads.
- Existing frontend-facing event names and fields remain covered during
  migration.

Mock at boundaries, not inside the unit under test. Prefer a typed fake over
deep monkeypatching of module globals. Every bug fix includes a failing test
that demonstrates the defect before the fix.

## Craftsmanship Rules

- One module has one cohesive reason to change, not necessarily one class.
- Names express domain intent; avoid `manager`, `helper`, and `utils` modules.
- Functions stay small through guard clauses and extraction, not clever
  one-liners.
- Keep cyclomatic complexity at 10 or below; refactor functions above 10 before
  extending them.
- Public functions and ports have precise return types. Avoid `Any` except at a
  third-party boundary, and narrow it immediately.
- Use immutable data by default. Mutability must have an owner and lifecycle.
- Comments explain why, constraints, or protocol quirks; code explains what.
- Do not introduce an abstraction before its boundary or variation exists.
- Delete superseded code during migration; do not retain compatibility wrappers
  without a concrete consumer.
- Keep commits and refactor phases behavior-preserving and independently
  reviewable.

Run all backend quality gates for every structural change:

```bash
cd backend
uv run ty check .
uv run ruff check .
uv run pytest
```

## Enforcement

Code review must reject imports that violate the dependency rule. Initially,
Ruff and `ty` provide syntax and type feedback; add an import-boundary tool only
if repeated violations show that review is insufficient. Do not add tooling
preemptively.

The following checks are simple and mandatory:

- `src/domain/` imports only the standard library and sibling domain modules.
- `src/application/` imports only the standard library, domain, and its own
  ports.
- Pydantic models live in presentation, infrastructure, or explicit AI output
  schema modules.
- FastAPI route functions contain transport logic, not business policy.
- Concrete dependencies are assembled in `bootstrap.py`.

## Migration Plan

Migrate vertically in small, behavior-preserving slices. Do not create the full
target tree first.

1. **Establish configuration boundary.** Introduce internal immutable settings,
   retain Pydantic for TOML validation, and move layered resolution into an
   application service. Update agent builders to consume internal settings.
2. **Extract model information use case.** Separate HTTPX catalog access from
   model matching and fallback policy. Keep the model-information contract
   unchanged.
3. **Split HTTP composition.** Add `create_app()`, routers, dependencies, and a
   lifespan-managed composition root. Remove configuration and global store
   creation from route bodies.
4. **Separate delegation policy from streaming.** Move lifecycle and usage rules
   to application/domain types; leave native-event and Vercel conversion in
   adapters.
5. **Separate observability data from hooks.** Keep metrics and aggregation
   framework-neutral; adapt Pydantic AI callbacks in infrastructure.
6. **Simplify project tools.** Replace stateless service wrappers with functions
   and inject only services that own state or external dependencies.
7. **Remove old modules and compatibility imports.** Update tests to mirror the
   final boundaries and run all quality gates.

Each phase must preserve public HTTP and frontend streaming contracts unless a
separate decision explicitly changes them.

## Consequences

Positive consequences:

- Business decisions become visible and directly testable.
- Pydantic and provider changes affect adapter code rather than the whole app.
- FastAPI endpoints become smaller and easier to review.
- Agent orchestration, cancellation, and usage accounting gain explicit owners.
- External resources and mutable state gain clear lifetimes.

Trade-offs:

- Boundary mapping adds some code.
- Developers must decide whether a rule is structural validation or business
  policy.
- Pydantic AI streaming has an intentional adapter-to-adapter integration seam.
- During migration, old and new structures will temporarily coexist.

These costs are accepted because they target current coupling without imposing
the ceremony of strict hexagonal architecture.
