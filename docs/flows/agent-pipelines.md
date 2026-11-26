# How each agent works

**Trigger:** one orchestrator tool call, or one helper-agent call inside a pipeline.
**Outcome:** a structured payload the browser renders, with every model-written number and link
verified by code. **Reader:** a developer tuning a prompt, a guard or a step. **Last verified:**
2026-11-26.

Rule that shapes all three: **code does everything it can; an agent is used only for a language task,
and its output is re-checked by code.** `web_research` and `shopping` are deterministic pipelines;
`travel` is the one specialist whose agent picks among a few tools
([ADR 001](../adr/001-one-agent-per-job.md)).

## `web_research` — search, read, one model call writes the answer

`ResearchWeb` (`backend/src/application/web_research.py`), engine per [ADR 002](../adr/002-web-access-searxng-duckduckgo-crawl4ai.md).

```mermaid
sequenceDiagram
    autonumber
    participant R as ResearchWeb
    participant C as Crawl4AI reader
    participant D as DuckDuckGo search
    participant S as synthesizer agent
    participant G as code guards

    R->>C: optional fetch of the url the orchestrator already has, first source
    C-->>R: markdown plus Schema.org rating via extract_rating
    R->>D: search with the review query derived from that page
    D-->>R: hits plus the engines that did not answer
    R->>C: read the top hits in parallel, READ_CONCURRENCY 4
    C-->>R: BM25 filtered excerpt per page, MIN_EXCERPT_CHARS fallback
    opt detailed and no known page
        R->>C: crawl_site, BFS depth 1, 3 pages, same domain, keyword scored
    end
    R->>S: question plus build_context of the sources
    S-->>R: cited answer text
    R->>G: clean_citations clamps the numbered references
    R-->>R: ResearchResult ok with cited_sources, or no_results naming the engines
```

Depth is one of two profiles, not a knob the model chooses: `QUICK` (3 pages, 3 000 chars) for a first
search, `REFINED` (5 pages, 8 000 chars, 3 review-recommended models) once the user has answered the
questions. A search that raises with no known page stops at `search_unavailable`; unreadable pages are
dropped, and if nothing is readable the engine **snippets** are used as sources.

## `shopping` — one planning call, then real shops, then one ranking call

`CompareProducts` (`backend/src/application/shopping.py`), engine per
[ADR 002](../adr/002-web-access-searxng-duckduckgo-crawl4ai.md).

```mermaid
sequenceDiagram
    autonumber
    participant P as CompareProducts
    participant W as ResearchWeb
    participant L as product_planner agent
    participant C as Crawl4AI reader
    participant O as schema_org extractor
    participant X as offer_extractor agent
    participant K as offer_ranker agent

    opt refined only
        P->>W: gather best <product> review
    end
    P->>L: need, budget and the review context
    L-->>P: store_query and candidate models
    P->>P: validated_models keeps only models whose words appear in the sources
    P->>C: fetch each merchant search page, SHOPPING_CONCURRENCY 5
    C-->>P: listing html and its links
    P->>P: find_product_links and best_links score the links by the need words
    P->>C: fetch each product page
    C-->>P: html for Schema.org, markdown for the fallback
    P->>O: extract_offers from JSON-LD aggregateRating and Offer
    opt page declares no offer at all
        P->>X: extract from the markdown, then price_in_text must agree
    end
    P->>P: within_budget filters before ranking, top MAX_RANKED_OFFERS 8
    P->>K: need and the kept offers
    K-->>P: relevance order, best value, highlights
    P->>P: apply_ranking, grounded_highlights and with_lowest_price_badge, top 5
```

A shop that answers nothing is a `MerchantIssue` (blocked, layout changed, no price found) shown to
the user, never a retry the model invents. Prices come from Schema.org first; the LLM extractor is a
last resort and its price must appear in the page text.

## `travel` — the agent iterates over six live tools

`PydanticAITravelPlanner` (`backend/src/infrastructure/agents/travel.py`) against the trvl MCP server.

```mermaid
sequenceDiagram
    autonumber
    participant T as travel agent
    participant H as tool_call_hook
    participant M as trvl MCP server
    participant L as LLM travel model

    T->>L: the orchestrator brief, instructions from travel.md
    L->>T: tool call search_flights or search_dates or search_accommodations or search_ground or get_weather or travel_guide
    T->>H: MCPToolset filtered to the six TRAVEL_TOOLS
    H->>M: call, 120s timeouts
    M-->>H: about 20 KB of results
    H->>H: shrink_result keeps 6 rows per list and 8 000 chars
    H-->>T: compact JSON, or a message telling the model the tool failed and not to guess
    T->>L: result, up to 8 tool calls
    L-->>T: the trip proposal
```

The filter is not decoration: the server exposes about 70 tools, and a 1.7B model mis-picks tools at
that size. The two aggregate tools are excluded because the server's own output schema rejects them
when one source has no result. The trvl container has no browser, so cookie-dependent sources answer
with a status rather than results.

## Helper agents

| Agent | Prompt file | Output | Guard applied by code |
| --- | --- | --- | --- |
| `question_writer` | `questions.md` | `QuestionnaireOutput` | `build_questionnaire` keeps ≤3 questions, 2–4 options each; a question with one option is dropped |
| `synthesizer` | `web_research.md` | text | `clean_citations` clamps `[n]` to the number of sources, `cited_sources` rebuilds the list |
| `product_planner` | `shopping_planner.md` | `PlanOutput` | `validated_models` drops models not present in the sources |
| `offer_extractor` | `offer_extractor.md` | `ExtractedOffer` | `to_offer` and `price_in_text` reject an invented price |
| `offer_ranker` | `shopping_ranker.md` | `RankingOutput` | `apply_ranking` ignores out-of-range indexes, `grounded_highlights` keeps only phrases found in the product's own text |

Built the same way (`build_helper_agent`): one Markdown prompt, `ModelSettings(thinking=False)` — the
unified thinking setting, dropped by models without thinking control — `retries=3`, structured
`PromptedOutput`, and a toolset only when the job needs one. They never see the chat, only the exact
context the pipeline assembled for them.

## What is deliberately not done

- No agent reads a raw page in full: the crawl filters to a query-relevant excerpt first.
- No agent writes prices, links or source lists: the payload is JSON and the browser renders it.
- No retry loop around a model: the bounded retries of `build_helper_agent` plus one fallback path per
  stage, so a run cannot spend the context window re-asking the same question.
