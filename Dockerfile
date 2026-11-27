# Ready-to-use image: the API process serves the built Vue app at /, so one container
# answers http://localhost:8000 for both the console and the /api endpoints.

# --- build the frontend -------------------------------------------------------
FROM node:22-alpine AS web

WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Empty VITE_API_URL: the bundle then calls its own origin (/api/...), which is this same
# container, so no CORS origin and no proxy are needed. Overrides the dev .env file.
RUN printf 'VITE_API_URL=\n' > .env && npm run build

# --- API + the built artifact -------------------------------------------------
FROM python:3.14-slim-bookworm AS api

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/backend/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv \
 && uv sync --frozen --no-dev --no-install-project \
 && rm -rf /root/.cache/uv

COPY backend/src ./src
COPY backend/system_prompts ./system_prompts
COPY backend/main.py backend/config.example.toml ./
# Crawl4AI reads pages with an in-process Playwright Chromium, so the browser lives in the
# image (2.9GB total). shortcut: point the reader at Crawl4AI's HTTP API to ship a slimmer image.
# libatomic1 first: Playwright's bundled Node needs it before --with-deps can list the rest.
RUN apt-get update && apt-get install --no-install-recommends -y libatomic1 \
 && rm -rf /var/lib/apt/lists/* \
 && python -m playwright install --with-deps chromium \
 && chmod -R a+rX /opt/playwright

COPY --from=web /web/dist ./static
# COPY keeps the host modes, and this tree is owner-only (0700): make everything the app user
# reads world-readable, source, prompts and the built artifact alike.
RUN chmod -R a+rX,u+w ./src ./system_prompts ./static ./main.py ./config.example.toml

ENV STATIC_DIR=/app/backend/static \
    CONFIG_PATH=/config/config.toml \
    PYTHONPATH=/app/backend

RUN useradd --create-home app
USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=20s CMD python -c \
 "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "--factory", "src.bootstrap:get_app", "--host", "0.0.0.0", "--port", "8000"]
