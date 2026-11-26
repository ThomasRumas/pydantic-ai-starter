# Decision: web access through DuckDuckGo for research, self-hosted SearXNG for shopping, Crawl4AI for reading pages

## Status

Accepted.

Date: 2026-11-26. Deciders: Thomas Rumas.

## Scope

`backend/src/application/ports.py` (`WebSearch`, `PageReader`),
`backend/src/infrastructure/crawling/` (`duckduckgo.py`, `searxng.py`, `crawl4ai_reader.py`,
`merchants.py`), `compose.yml`, `searxng/settings.yml`. The `web_research` and `shopping`
specialists of [ADR 001](./001-one-agent-per-job.md).

## Context

The assistants must reach the live web: search for a query, then read the pages it found, then read
merchant product pages to get a price. The whole stack runs on a laptop against a local small model,
so the web layer must work without paid search APIs, must degrade gracefully when a site or an engine
does not answer, and must not hand a raw 20 KB page to a 32k context.

Three options were tried in production code over the last months (see `52c8ac1` and `332e955`):
Pydantic AI's built-in DuckDuckGo tool, a self-hosted SearXNG instance, and Crawl4AI for page
reading. What each one is good and bad at was learned by running them, not by reading their docs.

## Decision

Keep all three, each at one job, behind the two ports:

| Job | Implementation | Wiring today |
| --- | --- | --- |
| Search for a research question | **DuckDuckGo** via Pydantic AI's `DuckDuckGoSearchTool` over `ddgs` | `research_search` in `bootstrap.py` |
| Search for a product | **SearXNG** (self-hosted, JSON API) | `shopping_search` in `bootstrap.py` |
| Read a page, list a site | **Crawl4AI** `AsyncWebCrawler` (one shared Chromium) | `reader` in `bootstrap.py` |

The application layer talks only to `WebSearch` and `PageReader`; an engine is chosen per specialist,
not globally, and can be swapped in one line in the composition root.

## Strengths and weaknesses found by running them

| Option | Strengths observed | Weaknesses observed |
| --- | --- | --- |
| **DuckDuckGo (`pydantic_ai.common_tools.duckduckgo` + `ddgs`)** | No deployment, no key, no quota; ships with Pydantic AI; good enough for open questions and reviews; one class, no HTTP code | Reports failure only by **raising** — `ddgs` never answers with an empty list, so a `no_results` reason cannot be built from it; it exposes **no per-engine status**, so "which engine failed and why" is unknowable; `ddgs` sends one engine per 10 wanted results, so a low `max_results` leaves a single engine answering (hence `MAX_RESULTS = 20` in `duckduckgo.py`) |
| **SearXNG (self-hosted, `format=json`)** | Multi-engine fan-out with no API key, no upstream cost, local privacy; returns `unresponsive_engines`, which is what makes an honest "the search engines did not answer: …" possible; `shopping` can be given an engine tuned for shops | Engines silently return **nothing** (CAPTCHA, throttling) instead of failing, so a retry with the keywords only (`keywords(query)`) is needed; the engine list has to be curated — verified live 2026-11-25 in `searxng/settings.yml`: `google`/`qwant` answer "access denied", `brave`/`mojeek` return unusable `go/v1` redirect URLs, and `bing` ships `"disabled": true` so `keep_only` alone does not re-enable it; recent builds refuse to load the wikipedia engine without a `contact_url`; an extra container to run and to keep port 10000 local |
| **Crawl4AI (`AsyncWebCrawler`, BM25/pruning filters, BFS deep crawl)** | Reads JavaScript-rendered pages that a plain HTTP client gets nothing from; `BM25ContentFilter(user_query=…)` returns a query-relevant excerpt instead of a full page; `BFSDeepCrawlStrategy` + `DomainFilter` + `KeywordRelevanceScorer` scopes a site crawl to the pages that matter; gives `links` and raw `html`, which is what Schema.org extraction needs | Heavy and slow: one Chromium kept alive for the process, one Playwright browser install; anti-bot sites are **blocked, not bypassed** (Amazon.fr answers an HTTP 202 challenge, `reliable=False` in `merchants.py`); `CacheMode.BYPASS` is deliberate — prices and stock change, so nothing may be cached; a page can succeed and still carry no usable text (`MIN_EXCERPT_CHARS` falls back to the raw markdown) |
| **Pydantic AI's search tool alone, with no port** | Would be the least code | Rejected: it pins one engine inside the use case, gives no `unresponsive_engines` reporting, no way to use SearXNG for shopping, and no deterministic fallback to search snippets when a page cannot be read |

## Decision rules

- Application code MUST depend on `WebSearch` / `PageReader` only; importing `ddgs`, SearXNG or
  Crawl4AI outside `src/infrastructure/crawling/` is a layering error.
- A search engine MUST state why it produced nothing: either the engines that did not answer
  (`SearchOutcome.unresponsive`) or a raised `WebSearchUnavailableError` — never a silent empty list.
- A failed search MUST fall back to the engine's own snippets (`ResearchWeb.gather_sources`) so the
  answer still has sources; a failed page read is dropped, never guessed.
- The SearXNG engine list MUST stay curated in `searxng/settings.yml` with the reason recorded, and
  the port MUST stay bound to 127.0.0.1.
- Prices MUST come from Schema.org JSON-LD first; the LLM extractor MAY run only when a page declares
  no offer at all (`_product_offer`), and `price_in_text` MUST confirm the price appears in the text.
- A merchant MUST stay declared in code (`MERCHANTS`) with its search URL and its product-link
  pattern; a merchant known to block bots MUST keep `reliable=False` and its failures MUST be shown
  to the user, never bypassed with a proxy.
- Page reading MUST not cache (`CacheMode.BYPASS`) and MUST bound the crawl
  (`MAX_CRAWL_DEPTH = 1`, `MAX_CRAWL_PAGES = 3`, `READ_CONCURRENCY = 4`, `SHOPPING_CONCURRENCY = 5`).

## Rationale

DuckDuckGo is the cheapest possible thing that works for open research, and the local model does not
need per-engine telemetry there. SearXNG is kept where the multi-engine fan-out and the
`unresponsive_engines` report actually pay for the container: shopping, where an empty result set has
to be distinguished from a blocked shop. Crawl4AI is the only thing that reads JS-rendered merchant
pages at all, and its content filters are what keep the pages small enough for a 32k context.
Nothing is used for a reason it was not tested for: no search is asked to be authoritative, no crawl
is asked to beat a bot wall.

## Alternatives considered

- **One search provider for everything (paid API, e.g. Tavily/Brave)**: rejected for the starter —
  adds a key and a cost to a demo, and would not fix the "read the page" problem anyway.
- **SearXNG for research too**: rejected after `332e955` — the curated engine list is shorter than
  SearXNG's default and the JSON API costs an extra hop for a job DuckDuckGo already does well.
- **Plain `httpx` fetching instead of Crawl4AI**: rejected — the merchants render their prices with
  JavaScript, and a raw HTML fetch yields no price and no Schema.org for most of them.
- **Giving the agent a browsing tool (browser-use style autonomy)**: rejected — every extra browsing
  call is minutes of crawling and blows the tool list that [ADR 001](./001-one-agent-per-job.md)
  keeps small. The crawl is done by code, the model only writes the language part.

## Consequences

- Positive: no paid key anywhere in the demo path; honest failure messages (`no_results` names the
  engines, shopping names the shop that answered nothing); each specialist uses the engine that suits
  it; the pages handed to the model are query-filtered excerpts, so the small model stays within its
  window; merchant behaviour is a data table, so adding a shop is one entry.
- Negative: three web dependencies to keep (ddgs, a SearXNG container, Crawl4AI + Chromium); results
  are as good as a free engine's ranking, and no engine is authoritative; scraping real shops breaks
  silently when their layout or their bot wall changes (`no product found (blocked or layout
  changed)`); latency is tens of seconds per specialist run.
- To watch: the curated engine list (`searxng/settings.yml`, dated 2026-11-25) and the merchant link
  patterns are the two things that age first. If `unresponsive` grows to every engine, SearXNG is no
  longer worth its container. If more merchants are added, the concurrency caps have to be revisited.

## Exceptions

- **Amazon.fr** is kept in the merchant list although it blocks automated browsers (HTTP 202
  challenge): its failures are reported to the user rather than bypassed, so the list stays honest
  about what was searched.
- The **trvl** MCP server (travel) is not part of this decision: it fetches travel data on its own,
  and its container has no browser, so cookie-dependent sources answer with a status instead of
  results.

## Related

- [ADR 001 — one agent per job](./001-one-agent-per-job.md)
- [Agent pipelines](../flows/agent-pipelines.md),
  [C4 views](../architecture/c4.md)
- [Agents, crawling and observability](../backend/agents-and-observability.md)

## References

- `backend/src/infrastructure/crawling/duckduckgo.py`, `searxng.py`, `crawl4ai_reader.py`,
  `merchants.py`
- `backend/src/application/web_research.py`, `shopping.py`
- `searxng/settings.yml` (engine curation, live-verified 2026-11-25)
- Commits `52c8ac1` (SearXNG engine curation) and `332e955` (DuckDuckGo for research, SearXNG kept for shopping)
- [SearXNG documentation](https://docs.searxng.org/), [Crawl4AI](https://crawl4ai.deepan.ai/),
  [Pydantic AI DuckDuckGo tool](https://ai.pydantic.dev/community/)
