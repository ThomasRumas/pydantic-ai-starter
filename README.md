# Pydantic AI starter

Documentation index: [docs/README.md](docs/README.md).

Backend uses an orchestrator and three specialists:

- `orchestrator_agent` decides what to do (system prompt: `backend/system_prompts/orchestrator.md`)
  and exposes four tools: `ask_user_questions` (all the missing details in one call, shown as a form),
  `web_research`, `shopping` and `travel`.
- `web_research` searches the web with DuckDuckGo (`ddgs`), reads the pages with Crawl4AI and writes a cited answer.
- `shopping` searches the configured merchants (`backend/src/infrastructure/crawling/merchants.py`),
  reads their product pages (Schema.org) and returns ranked recommendations.
- `travel` is an agent that reads live flights, stays, ground transport and weather from the
  [trvl](https://github.com/MikkoParkkola/trvl) MCP server (a Docker container) and writes a trip
  proposal. trvl is licensed PolyForm Noncommercial: free for non-commercial use only.

Every agent has its system prompt as Markdown in `backend/system_prompts/`. `web_research` and
`shopping` are deterministic pipelines (code does everything it can, helper agents only handle
language tasks); `travel` lets its agent pick among a few trvl tools.

The trvl container has no browser, so the sources that rely on browser cookies (some hotel and rail
sites) answer with a status instead of results. Set `TRVL_TOKEN` in a root `.env` (and in the
backend's environment) to replace the default local token.

## Run

```sh
docker compose up -d searxng trvl   # web search on :10000 (SEARXNG_URL), travel MCP on :10001 (TRVL_URL)
cd backend
uv run playwright install chromium  # browser used by Crawl4AI, once
cp config.example.toml config.toml
# edit credentials and endpoint
uv run main.py
```

## Run with Docker

The image builds the Vue console and serves it from the API process, so one container answers
`http://localhost:8000` for both the UI and `/api`:

```sh
cp backend/config.example.toml backend/config.toml   # then fill in credentials
docker compose up --build                            # UI + API on :8000, search and travel built in
```

`docker compose up --build` starts `app`, `searxng` and `trvl`, mounts your `config.toml` read-only and
binds port 8000 to loopback only (the log feed is unauthenticated). Add `--profile llama` to also run
llama.cpp on `:8080` and point `base_url` in `config.toml` at `http://llama-server:8080/v1`. The image
carries Chromium for Crawl4AI, which makes it about 3 GB; `shm_size` is set for it.

Dev still runs separately: `cd frontend && npm run dev` on `:5173` with the backend on `:8000`.

Backend logs (`LOG_LEVEL`, default `INFO`) use uvicorn's console format. The same records, including
uvicorn's, are streamed to the browser through `WS /api/logs/ws` (Logs screen). The feed is not
authenticated: run it locally only.

`POST /chat` is handled by the orchestrator. Its delegation tools run the
specialists with the parent usage budget. Compaction, Logfire/Pydantic AI
observability hooks, and session metrics remain enabled.

## Layered configuration

`backend/config.example.toml` uses `[defaults]` for shared `api_key`,
`base_url`, `model`, and `context_window`. Optional `[agents.orchestrator]`,
`[agents.web_research]`, and `[agents.shopping]` tables override individual
fields; omitted fields inherit defaults. Legacy flat config files remain valid.

## Checks

```sh
cd backend
uv run ty check .
uv run ruff check .
uv run pytest
```
