# Agents, crawling and observability

Status: **Accepted**. Complements [architecture.md](./architecture.md).

## Agents

```mermaid
flowchart TD
    UI["Chat UI (Vercel AI SDK)"] --> ORCH
    subgraph ORCH["Orchestrator (system_prompts/orchestrator.md)"]
        D{"Decide"}
        D -->|detail missing| ASK["ask_user_questions: all questions in one call"]
        D -->|buy / compare| B
        D -->|facts / reviews / page| A
    end
    subgraph A["web_research(question, url, detailed)"]
        S["SearXNG"] --> R["Crawl4AI: read pages"] --> SY["1 LLM call: cited answer"]
    end
    subgraph B["shopping(product, budget, detailed)"]
        P["1 LLM call: French store query"] --> M["Crawl4AI: every merchant"] --> J["Schema.org JSON-LD"]
        J --> RK["1 LLM call: relevance, order, highlights, best value"] --> K["Code: budget, badges, top 5"]
    end
```

Code does everything it can; helper agents only handle language tasks and their output is
checked by code (`clean_citations`, `validated_models`, `price_in_text`, `grounded_highlights`,
`apply_ranking`).

| Layer | Modules |
|---|---|
| domain | `research.py`, `shopping.py`, `schema_org.py`, `pages.py`, `questions.py`, `logs.py` |
| application | `web_research.py` (`ResearchWeb`), `shopping.py` (`CompareProducts`), `delegation.py`, `progress.py` (step reporting), `logs.py` (`StreamLogs`) |
| infrastructure | `crawling/` (Crawl4AI, SearXNG, merchants), `agents/` (orchestrator, helpers, `capabilities.py`, `prompts.py`, `tool_payloads.py`), `observability/` |

- **System prompts** are Markdown files in `backend/system_prompts/`, one per agent, loaded by file
  name (hard-coded in the module that builds the agent) and passed as `instructions=`.
- **Tool results** are structured JSON (`tool_payloads.py`). The browser renders them from the tool
  part; the model sees the same JSON, so it never retypes prices or links. Finished `shopping`,
  `web_research` and `ask_user_questions` parts are kept in the session (IndexedDB) because the model
  needs them to resolve "the second one" or to reuse a product link.
- **`ask_user_questions`**: a flat tool, `ask_user_questions(known, missing)`, two strings, and the
  only way to ask the user anything (its description says so: never write the questions in the reply,
  never invent a missing detail, all questions in one call). A small model called the previous nested
  schema (a list of questions, each with a list of options) badly and wrote its questions as plain
  text. The form is now written by a focused helper call (`PydanticAIQuestionWriter`, prompt
  `questions.md`, structured output) and the tool returns it as the result
  (`kind: "ask_user_questions"`): the browser renders the form from the tool *output*, one question at
  a time.
  `build_questionnaire` (`domain/questions.py`) brings the draft within the bounds (3 questions, 2 to
  4 distinct options each) by cutting instead of rejecting. If no form can be written, the tool
  answers with text and the orchestrator asks in one short message. Once it was called in a run,
  `select_tools` hides every tool so the model must stop and wait; after 2 batches in a row without a
  specialist call the tool itself is hidden. The answers come back as a normal user message
  (`1. Question: Option` per line).
- **Date**: the orchestrator and the travel agent get today's date in their instructions
  (`todays_date_instruction`), otherwise "this Saturday" is guessed.
- **`travel`**: unlike the two pipelines it is an agent (`infrastructure/agents/travel.py`) with the
  trvl MCP server as a toolset (`MCPToolset`, streamable HTTP, bearer token; `compose.yml` runs the
  `ghcr.io/mikkoparkkola/trvl` image with `TRVL_MCP_TOOL_MODE=full`). Only `TRAVEL_TOOLS` are
  exposed (flights, dates, stays, ground, weather, guide): a small model cannot pick among ~70 tools.
  - A `process_tool_call` hook makes each call a step of the specialist (panel + logs), keeps the best
    rows of each list and caps the result at 8,000 characters (a search answers with ~20 KB), and
    turns a failing call into text for the model instead of ending the run. The server validates its
    own output against a strict schema, so a source with no result can fail a call (`plan_trip` and
    `destination_info` did: they are not exposed).
  - At most 8 tool calls per proposal (`UsageLimits`). If the server cannot be reached the
    specialist answers `status: "unavailable"` with the URL, and the chat goes on.
  - The orchestrator asks (`ask_user_questions`) for origin, destination, dates and travelers first,
    then calls `travel` with a complete brief.
  - The container has no browser: sources that need browser cookies return a typed status instead.
  - trvl is licensed PolyForm Noncommercial.
- **Call limit**: at most 2 specialist calls per user message (`capabilities.py`). They may repeat the
  same specialist with a different question (there is no same-call dedupe: the cap is what bounds the
  crawling cost); after the second specialist returns, `select_tools` hides every tool.
- **Thinking**: helper agents pass the unified `ModelSettings(thinking=False)`. The framework drops it
  for models whose profile has no thinking control, so nothing provider-specific is coupled; for a
  local reasoning model, disable reasoning on the server instead.
- **Not supported**: Amazon.fr blocks automated browsers; its failure is reported as a merchant
  issue and there is no bypass.

## Logs

- Every module logs with `logging.getLogger(__name__)` and stable `key=value` messages
  (`crawl.page_fetched url=... status=... duration_ms=...`).
- `bootstrap.py` calls `configure_logging`: our `src.*` loggers use uvicorn's console formatter,
  and a `LogHub` handler is attached to them and to `uvicorn.error` / `uvicorn.access`.
- `session` and `agent` come from context variables (`application/log_context.py`) set per chat
  request and per specialist invocation; a filter stamps them on every record.
- `LogHub` keeps the last 1000 records and fans new ones out to subscribers (bounded queues, the
  oldest entry is dropped for a slow reader). Records may come from worker threads: they are handed
  to the event loop with `call_soon_threadsafe`.
- `WS /api/logs/ws` (`presentation/http/api/routers/logs.py`) sends the last 500 records, then the
  live ones, as `LogEntryMessage` JSON. The streaming rule covers HTTP responses only; a WebSocket
  has no SDK encoder, hence the plain `send_text` of a validated Pydantic model.
- The feed is **not authenticated** and logs include search queries and URLs: it is meant to run
  locally.
- The browser keeps at most 2000 entries; it starts from a clean list on every (re)connection
  because the server replays its history.
