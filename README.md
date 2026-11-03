# Pydantic AI starter

Backend uses three modular agents:

- `orchestrator_agent` exposes only delegation tools.
- `web_search_agent` exposes DuckDuckGo search and web fetch.
- `custom_tools_agent` exposes the existing `hello_world` tool.

## Run

```sh
cd backend
cp config.example.toml config.toml
# edit credentials and endpoint
uv run main.py
```

`POST /chat` is handled by the orchestrator. Its delegation tools run the
specialists with the parent usage budget. Compaction, Logfire/Pydantic AI
observability hooks, and session metrics remain enabled.

## Layered configuration

`backend/config.example.toml` uses `[defaults]` for shared `api_key`,
`base_url`, `model`, and `context_window`. Optional `[agents.orchestrator]`,
`[agents.web_search]`, and `[agents.custom_tools]` tables override individual
fields; omitted fields inherit defaults. Legacy flat config files remain valid.

## Checks

```sh
cd backend
uv run ty check .
uv run ruff check .
uv run pytest
```
