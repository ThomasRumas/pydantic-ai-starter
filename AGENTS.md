# Project goal 

- Create a Pydantic AI agent starter with observability and a stunning TUI based on Textual

<!-- ## Mandatory Subagent Session Recovery

Prevent context poisoning caused by malformed tool calls or failed tool execution. Whenever you detect that a delegated subagent has produced a malformed tool call, including but not limited to:
- Raw XML or pseudo-tool calls in assistant text, such as `<tool_call>`, `<function=...>`, or `<parameter=...>`, instead of a native tool invocation.
- An invalid, undeclared, or incorrectly formatted tool name.
- A tool call rejected or malformed by Strata/OpenCode.
- A repeated tool call that fails because the previous call was not properly executed.
- A tool execution failure followed by an attempt to repeat the same malformed call.

You MUST apply the following recovery procedure:
1. Immediately consider the affected child session contaminated.
2. Stop using that child session. Do not ask the subagent to repair its own conversation.
3. Do not resume, continue, or reuse the failed subagent's `sessionID`.
4. Start a completely new child session using the same agent type and the original task.
5. Explicitly omit the `sessionID` parameter from the new subagent invocation. Never pass the previous session ID, even if it is available in the execution result.
6. Reconstruct the new prompt using only:
   - The original task and confirmed requirements.
   - Relevant project context and necessary file paths.
   - A short description of the previous failure, if useful.
   - A concise summary of any verified work already completed.
7. Never copy the failed conversation's full history into the new session.
8. Verify the new session's result independently before accepting it.

### Retry Limits

- Allow a maximum of 2 fresh-session retries after the initial failed attempt.
- Each retry MUST create a new session without the previous `sessionID`.
- If a fresh session also produces malformed tool calls, discard it and create another fresh session, subject to the retry limit.
- Never enter an unlimited retry loop.
- After exhausting the retries, stop delegation for that task and report `NEEDS_ATTENTION` to the user, including the failure reason.

### Important Distinction

A normal task failure is not automatically a malformed-tool-call failure.
Apply this recovery procedure specifically when tool calling is malformed, rejected, or demonstrably broken.
For ordinary implementation errors, missing requirements, test failures, or legitimate tool results, follow the normal workflow and do not unnecessarily discard the session.
This rule has priority over any instruction to resume or continue a failed child session. -->

## Tool Calling Rules

- Use ONLY tools explicitly available in the current session.
- NEVER invent, guess, rename, or reconstruct tool names.
- Respect exact tool names, namespaces, prefixes, and argument schemas, especially for MCP servers and custom plugins.
- Never assume that tools available in another session or environment are also available here.
- Always use the native tool-calling mechanism. NEVER output tool calls as raw XML, JSON, or plain text.
- Never manually generate `<tool_call>`, `<function=...>`, or `<parameter=...>` syntax.
- Validate tool names and arguments against their actual definitions before calling.
- If a tool call fails, inspect the error and reassess the available definitions before retrying.
- Never retry with guessed tool names or undocumented parameters.
- After two consecutive failures, stop and report the issue.
- Never assume a tool executed successfully without receiving its result.
- Prefer reporting an unavailable tool over fabricating an invocation.
**Priority:** Actual runtime tool definitions always override assumptions, memories, documentation examples, and naming conventions.

## Backend

### Guardtrails

- `uv run ty check .`
- `uv run ruff check .`
- `uv run pytest`
- `bash .opencodereview/checks/fastapi.sh` (the fastapi stack gate: the three guards above plus static resolution of the installed check globs)

### Testing strategy 

- The test always need to use `hypothesis` when needed.
- Do always proper mock when needed. 

## Frontend

### Guardtrails

- `npm run lint`
- `npm run test:unit`

### Feature validation 

Always use `playwright-cli` to validate the web page is working on `http://localhost:5173/`

