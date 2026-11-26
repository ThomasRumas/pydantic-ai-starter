# Documentation index

One document answers one question. Numbers in the ADR table are decision records; the rest are views
and flows kept next to the code.

## Decisions (`docs/adr/`)

| # | Question | Document |
| --- | --- | --- |
| 001 | Why is the system cut into one orchestrator, three specialists and five helper agents? | [001-one-agent-per-job.md](./adr/001-one-agent-per-job.md) |
| 002 | Why DuckDuckGo for research, SearXNG for shopping and Crawl4AI for pages — and what each is bad at? | [002-web-access-searxng-duckduckgo-crawl4ai.md](./adr/002-web-access-searxng-duckduckgo-crawl4ai.md) |
| — | Which layered architecture does the backend follow? | [backend/architecture.md](./backend/architecture.md) |

## Architecture (`docs/architecture/`)

- [c4.md](./architecture/c4.md) — context, containers and the component map of the API process.
  Interactive container view: [Archify HTML](../.archify/architecture-containers-20261126-132055/containers.html).

## Flows (`docs/flows/`)

- [frontend-backend.md](./flows/frontend-backend.md) — one chat round trip: request, stream chunks,
  delegated events, abort path, log feed.
- [orchestrator-delegation.md](./flows/orchestrator-delegation.md) — how the orchestrator reaches each
  specialist, what the delegation wrapper guarantees, the ceilings.
- [agent-pipelines.md](./flows/agent-pipelines.md) — how `web_research`, `shopping`, `travel` and the
  helper agents actually work, step by step.

## Backend design notes (`docs/backend/`)

- [architecture.md](./backend/architecture.md) — layered modular monolith, ports at real boundaries (Accepted).
- [agents-and-observability.md](./backend/agents-and-observability.md) — agents, crawling, observability, session state (Accepted).

## Reading order

1. `docs/architecture/c4.md` — what exists and what it talks to.
2. `docs/flows/frontend-backend.md` — how the two halves talk.
3. `docs/flows/orchestrator-delegation.md` then `docs/flows/agent-pipelines.md` — what happens inside.
4. The ADRs — why it looks like this.
