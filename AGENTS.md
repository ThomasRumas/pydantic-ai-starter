# Project goal 

- Create a Pydantic AI agent starter with observability and a stunning TUI based on Textual

## Backend

### Guardtrails

- `uv run ty check .`
- `uv run ruff check .`
- `uv run pytest`

### Testing strategy 

- The test always need to use `hypothesis` when needed.
- Do always proper mock when needed. 

## Frontend

### Guardtrails

- `npm run lint`
- `npm run test:unit`

### Feature validation 

Always use `playwright-cli` to validate the web page is working on `http://localhost:5173/`

