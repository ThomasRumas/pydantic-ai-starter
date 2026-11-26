# Orchestrator delegation: how one agent reaches each specialist

**Trigger:** a `POST /api/chat` run starts the orchestrator. **Outcome:** the orchestrator either
answers, asks for the missing details, or delegates to `web_research`, `shopping` or `travel` — and
each delegation reports a full lifecycle to the browser. **Reader:** a developer adding a tool or a
specialist. **Last verified:** 2026-11-26.

Routing order is the prompt's (`backend/system_prompts/orchestrator.md`): answer from the conversation
→ `ask_user_questions` if a detail that changes the result is missing → `shopping` for buying or
comparing → `travel` for a trip → `web_research` for facts, reviews or a known page. Nothing else
about routing lives in Python.

```mermaid
sequenceDiagram
    autonumber
    participant Front as Browser AI SDK
    participant Router as chat router + DelegationBroker
    participant Orch as orchestrator_agent
    participant Model as LLM orchestrator model
    participant Tool as one of the four tools
    participant Spec as delegate_to_specialist

    Front->>Router: POST /api/chat
    Router->>Orch: run(history) with the broker as event sink
    Orch->>Model: instructions from orchestrator.md plus the tools left by select_tools
    Model-->>Orch: a tool call, or a short final comment
    Note over Orch,Model: select_tools drops every tool once ask_user_questions returned, drops all specialist tools after 2 specialist calls, and drops ask_user_questions after 2 question rounds
    alt a detail is missing
        Orch->>Tool: ask_user_questions(known, missing)
        Tool->>Tool: question_writer helper agent, output bounded by build_questionnaire
        Tool-->>Orch: questions_payload JSON, rendered by the UI as a one-question-at-a-time form
        Orch-->>Front: run stops; the answers arrive as the next user message
    else buy or compare
        Orch->>Tool: shopping(product, budget, detailed)
        Tool->>Spec: CompareProducts with a fresh RunUsage and a StepReporter
    else plan a trip
        Orch->>Tool: travel(request) with one self-contained brief
        Tool->>Spec: PydanticAITravelPlanner with the filtered trvl MCP toolset
    else facts, reviews or a known page
        Orch->>Tool: web_research(question, url, detailed)
        Tool->>Spec: ResearchWeb with a fresh RunUsage and a StepReporter
    end
    Spec--)Router: START then one TOOL event per step then COMPLETE or FAILED or CANCELLED
    Spec-->>Tool: specialist result
    Spec->>Spec: the specialist RunUsage is folded into the parent RunContext usage
    Tool-->>Orch: structured JSON payload from tool_payloads
    Orch->>Model: tool result, then a short comment at most 4 sentences
    Router-->>Front: merged stream: SDK chunks plus data-delegated-specialist
```

## What the delegation wrapper guarantees

`backend/src/application/delegation.py` is framework-neutral (it takes the usage factory, the
invocation-id factory and the cancellation predicate, so the application layer never imports
`pydantic_ai` types):

1. Allocates a **fresh `RunUsage`** per invocation, so the specialist's tokens are counted separately,
   then folds them into the parent's budget in the `finally` — the per-message cost stays honest even
   when the pipeline raises.
2. Binds the log context var (`agent_var`) so every log line carries `agent=<role>`.
3. Emits `START` (with the model and its context size) and a terminal `COMPLETE` / `FAILED` /
   `CANCELLED` with the token totals. The UI opens a panel on `START` and closes it on the terminal
   event.
4. `StepReporter` (`backend/src/application/progress.py`) wraps each named step of the pipeline
   (`search`, `read_pages`, `merchant:LDLC`, `rank`, `search_flights`…) as a `TOOL` event with
   `input-available` then `output-available` or `output-error`, and logs the duration.

## Ceilings, in code and not in a prompt

`backend/src/infrastructure/agents/capabilities.py` decides what the model may still call:

| Ceiling | Value | Effect |
| --- | --- | --- |
| `MAX_SPECIALIST_CALLS` | 2 per user message | a third specialist call is not offered at all: the model has to conclude, and each call costs minutes of crawling |
| `ASK_USER` once | after one form | every tool is dropped, so the run ends on the form |
| `MAX_QUESTION_ROUNDS` | 2 | after the second form, `ask_user_questions` disappears and the model must act |
| travel `MAX_TOOL_CALLS` | 8 | `UsageLimits(tool_calls_limit=...)`; over the limit → `TravelResult("unavailable")` instead of an exception |

## Errors and edge cases

- Specialist failure is not swallowed: the payload says what happened (`search_unavailable`,
  `no_results` naming the unresponsive engines, `TravelResult("unavailable")` naming the trvl URL), and
  the terminal event carries `output-error` to the panel. The orchestrator still gets a value, so it
  can tell the user instead of inventing one.
- Cancellation (`RunCancelled` / `asyncio.CancelledError`) is mapped to `CANCELLED`, and
  `DelegationBroker.close` synthesises a `CANCELLED` for anything still running when the client
  disconnects.
- A specialist may be called twice in one message with different arguments; the cap drops the tools
  after the second returned result, which is the only per-message guard.
