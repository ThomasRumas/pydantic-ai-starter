"""Travel specialist: an agent that reads live travel data from the trvl MCP server."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.mcp import CallToolFunc, MCPToolset, ProcessToolCallback
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.usage import RunUsage, UsageLimits

from src.application.progress import StepReporter
from src.domain.agents import AgentSettings
from src.domain.travel import TravelResult
from src.infrastructure.agents.common import build_helper_agent

logger = logging.getLogger(__name__)

TRAVEL_PROMPT = "travel.md"
# The server exposes ~70 tools: a small model gets the few that plan a trip. The two tools that
# also return flights and hotel prices in one call are left out: the server's own output schema
# rejects them when one source has no result.
TRAVEL_TOOLS = frozenset(
    {
        "search_flights",
        "search_dates",
        "search_accommodations",
        "search_ground",
        "get_weather",
        "travel_guide",
    }
)
MAX_TOOL_CALLS = 8
MAX_LIST_ITEMS = 6  # rows kept per list: the server ranks them, the best come first
MAX_RESULT_CHARS = 8_000  # a search answers with ~20 KB, too much for a local model's context
MAX_ERROR_CHARS = 200
MCP_TIMEOUT_S = 120.0  # flight and hotel searches take tens of seconds


def is_travel_tool(name: str) -> bool:
    return name in TRAVEL_TOOLS


def shrink_result(value: Any) -> str:  # noqa: ANN401
    """The tool result as compact JSON: best rows of each list, then cut to a fixed size."""
    text = json.dumps(_keep_best(value), ensure_ascii=False, separators=(",", ":"), default=str)
    if len(text) <= MAX_RESULT_CHARS:
        return text
    return f"{text[:MAX_RESULT_CHARS]}... [truncated]"


def _keep_best(value: Any) -> Any:  # noqa: ANN401
    if isinstance(value, list):
        return value[:MAX_LIST_ITEMS]
    if not isinstance(value, dict):
        return value
    kept: dict[str, Any] = {}
    for key, item in value.items():
        if isinstance(item, list) and len(item) > MAX_LIST_ITEMS:
            kept[key] = item[:MAX_LIST_ITEMS]
            kept[f"{key}_omitted"] = len(item) - MAX_LIST_ITEMS
        else:
            kept[key] = _keep_best(item) if isinstance(item, dict) else item
    return kept


def _brief(args: dict[str, Any]) -> str:
    return " ".join(f"{key}={value}" for key, value in args.items() if value not in (None, ""))[:80]


def tool_call_hook(reporter: StepReporter) -> ProcessToolCallback:
    """Wraps each tool call: one step of the specialist, a shorter result, no failure that escapes."""

    async def call(
        _context: RunContext[Any], call_tool: CallToolFunc, name: str, args: dict[str, Any]
    ) -> str:
        try:
            async with reporter.step(name, _brief(args)):
                result = await call_tool(name, args)
        except Exception as exc:
            message = f"{type(exc).__name__}: {str(exc)[:MAX_ERROR_CHARS]}"
            logger.warning("travel.tool_failed tool=%s error=%s", name, type(exc).__name__)
            return f"The tool {name} failed ({message}). Say so in the answer; do not guess."
        return shrink_result(result)

    return call


def build_toolset(url: str, token: str, reporter: StepReporter) -> AbstractToolset[None]:
    """The trvl server, limited to the travel tools."""
    toolset = MCPToolset(
        url,
        auth=token,
        process_tool_call=tool_call_hook(reporter),
        init_timeout=MCP_TIMEOUT_S,
        read_timeout=MCP_TIMEOUT_S,
    )
    return toolset.filtered(lambda _context, tool: is_travel_tool(tool.name))


class PydanticAITravelPlanner:
    def __init__(
        self,
        settings: AgentSettings,
        url: str,
        token: str,
        *,
        agent_factory: Callable[[StepReporter], Agent[None, Any]] | None = None,
    ) -> None:
        self._url = url
        self._agent_factory = agent_factory or (
            lambda reporter: build_helper_agent(
                settings,
                name="travel_agent",
                prompt_file=TRAVEL_PROMPT,
                toolsets=[build_toolset(url, token, reporter)],
                with_date=True,
            )
        )

    async def plan(self, request: str, reporter: StepReporter, usage: object) -> TravelResult:
        try:
            run = await self._agent_factory(reporter).run(
                request,
                usage=usage if isinstance(usage, RunUsage) else None,
                usage_limits=UsageLimits(tool_calls_limit=MAX_TOOL_CALLS),
            )
        except UsageLimitExceeded:
            logger.warning("travel.too_many_calls limit=%d", MAX_TOOL_CALLS)
            return TravelResult("unavailable", detail="The travel search used too many tool calls.")
        except Exception as exc:
            logger.error("travel.unavailable url=%s error=%s", self._url, type(exc).__name__)
            return TravelResult(
                "unavailable",
                detail=f"The travel search failed ({type(exc).__name__}); is trvl running at {self._url}?",
            )
        return TravelResult("ok", answer=str(run.output).strip())
