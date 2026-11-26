# Decision: one Pydantic AI agent per job (orchestrator, specialists, helpers)

## Status

Accepted.

Date: 2026-11-26. Deciders: Thomas Rumas.

## Scope

`backend/src/infrastructure/agents/`, `backend/system_prompts/`, `backend/config.example.toml`,
the orchestrator's four tools and their JSON payloads, and anything that adds an agent or a tool.
Complements the layered architecture in [architecture.md](../backend/architecture.md).

## Context

The starter runs **small local models**. `config/models.ini` serves `LiquidAI/LFM3-1.7B-GGUF:Q4_K_M`
through llama.cpp with `ctx-size = 32768`, and the same OpenAI-compatible endpoint can point at a
remote provider. Every agent, prompt and tool schema shares that window.

Small models become unreliable when the first prompt is huge and the tool list is long: they pick the
wrong tool, call it with invented arguments, or answer from their context instead of from the tool
result. The inputs that grow the first prompt are chat history, finished tool results, MCP tool
schemas (the trvl server exposes about 70 tools) and every skill or server description. The cost is
paid twice: the model misbehaves, and the context fills up until
`pydantic-ai-harness` compaction summarises it at 80 % of the window, which loses the details the
model needs to resolve "the second one".

The application's whole reason to exist is cutting the agents so that each one gets a small prompt
and few tools, which lets a 1.7B model do real work.

## Decision

Cut the agents by job, one responsibility each:

- **`orchestrator_agent`** decides what to do and owns exactly four flat tools
  (`ask_user_questions`, `web_research`, `shopping`, `travel`). Its prompt is 27 lines of routing
  rules (`backend/system_prompts/orchestrator.md`).
- **Specialists** (`web_research`, `shopping`, `travel`) are delegated by those tools. They never see
  the chat: the orchestrator passes one self-contained brief.
- **Helper agents** do one language task each with structured output: `question_writer`,
  `synthesizer`, `product_planner`, `offer_ranker`, `offer_extractor`.
- **Code does everything it can** (search, crawl, Schema.org extraction, budget, ordering, badges) and
  validates every model answer before it is shown.

Each role resolves its own `AgentSettings`, so the orchestrator, the specialists and the helpers can
run on different models and providers.

## Rules

- Every agent MUST have its own Markdown file in `backend/system_prompts/`, loaded by the module that
  builds it and passed as `instructions=`. No prompt inlined in Python.
- An agent MUST be given only the tools it needs. The trvl MCP toolset MUST stay filtered to the six
  `TRAVEL_TOOLS`; a helper agent gets no toolset unless its job needs one.
- A specialist MUST be self-contained: it is called with one complete brief (product, budget, dates,
  travelers, link) and MUST NOT receive the conversation.
- Tool results MUST be structured JSON (`infrastructure/agents/tool_payloads.py`), so the model never
  retypes a price, a link or a source list; the browser renders those parts directly.
- Every model output MUST be re-checked by code before use: `clean_citations`, `validated_models`,
  `price_in_text`, `grounded_highlights`, `apply_ranking`, `build_questionnaire`.
- A helper agent MUST set `ModelSettings(thinking=False)` and MUST return a structured type
  (`PromptedOutput`), never free text that the code then parses.
- Every role MUST stay configurable on its own (`[agents.<role>]` inheriting `[defaults]`), and the
  model used by a specialist run MUST be reported to the UI (`DelegationEvent` `start`).
- A run MUST stay under a per-message ceiling: `MAX_SPECIALIST_CALLS = 2`,
  `MAX_QUESTION_ROUNDS = 2`, `MAX_TOOL_CALLS = 8` for travel. The ceiling is enforced in
  `infrastructure/agents/capabilities.py` and `pydantic_ai.UsageLimits`, not in a prompt.
- A new capability MUST be added as a new agent or a new flat tool on the orchestrator; adding a tool
  to the orchestrator MUST NOT exceed four, and MUST NOT pass raw MCP output to the model
  (`travel.shrink_result` trims it first).

## Rationale

A small model is reliable when the first prompt is short and the choice it makes is small. Splitting
by job keeps each first prompt at one page, keeps each tool list at what that job can do, and moves
the fragile parts (prices, links, rankings) out of the model and into deterministic code that is
testable. It also makes the model choice per-job: a tiny model is enough for the planner or the
extractor, and the routing job can use a bigger one when the operator configures it. Finally, the
bounded tool list makes the number of calls predictable, which is what keeps a 32k local window
usable without aggressive compaction.

## Alternatives considered

- **One agent with every tool and every MCP server attached**: rejected — the tool choice is the main
  failure mode of small models, the tool schemas alone fill the window, and one bad run costs the
  whole conversation.
- **Let the agent plan autonomously** (dynamic tool discovery, "agent decides" prompts): rejected —
  the planner would need a large model and every run would be unpredictable in call count and cost.
  Iteration is kept only where it genuinely helps (travel).
- **One generic RAG pipeline instead of `web_research`/`shopping`**: rejected — the two jobs need
  different sources and different rules (merchant Schema.org vs. any page), and merging them would
  put the merchant logic back into the prompt.
- **Fine-tuning a small model for this task**: rejected for now — it buys per-job reliability at a
  cost the starter has no (training data, GPU, eval), and the prompt/tool split already gives it.

## Consequences

- Positive: prompts stay auditable as Markdown; each job can use its own model, price and provider;
  hallucinated prices, links and claims are impossible to display (they are filtered by code); the
  call count per user message is bounded, so the 32k window and the crawling budget are predictable;
  a specialist can be replaced or re-tuned without touching the routing.
- Negative: more moving parts (4 tools, 4 roles, 5 helper agents, JSON payloads), so a change can
  need one prompt, one payload and one UI renderer at once. Specialists have no memory: the
  orchestrator can lose context and produce a weak brief. Delegation adds latency (each specialist
  run starts its own model turns plus real crawling).
- To watch: if a specialist gets enough tools to need its own router, that is the signal to split it
  further, not to enlarge its prompt. If compaction (`COMPACT_THRESHOLD = 0.8`) starts firing on the
  first answer, the brief or the retained tool parts are too big. If the local model still mis-calls
  a tool, reduce that agent's tool list before adding prompt text.

## Exceptions

- **`travel` is the one agent that picks its own tools** (six trvl tools, up to 8 calls, results
  shrunk to six rows and 8 KB). Trip planning needs iteration over flights, stays, transport and
  weather; a fixed pipeline would re-run the whole search for each step. The two trvl tools that
  return flights and hotel prices in one call are excluded because the server's own output schema
  rejects them when a source has no result.

## Related

- [ADR 002 — web access: DuckDuckGo, SearXNG, Crawl4AI](./002-web-access-searxng-duckduckgo-crawl4ai.md)
- [C4 views](../architecture/c4.md)
- [Orchestrator delegation flow](../flows/orchestrator-delegation.md),
  [agent pipelines](../flows/agent-pipelines.md)
- Existing decision: [Backend architecture](../backend/architecture.md)

## References

- `backend/src/infrastructure/agents/orchestrator.py`, `capabilities.py`, `common.py`, `helpers.py`,
  `travel.py`, `tool_payloads.py`
- `backend/src/application/delegation.py`, `progress.py`
- `backend/system_prompts/orchestrator.md`
- `config/models.ini` (local 1.7B model, `ctx-size = 32768`)
- [Pydantic AI harness compaction](https://ai.pydantic.dev/) — `pydantic_ai_harness.compaction`
