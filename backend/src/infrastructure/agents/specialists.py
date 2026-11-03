"""Concrete specialist agent adapters."""

from __future__ import annotations

from pydantic_ai import Agent, Tool
from pydantic_ai.common_tools.duckduckgo import duckduckgo_search_tool
from pydantic_ai.common_tools.web_fetch import web_fetch_tool

from src.domain.agents import AgentSettings
from src.infrastructure.agents.common import OnUsage, build_configured_agent
from src.infrastructure.agents.tools import hello_world


def build_web_search_agent(
    settings: AgentSettings, *, tracker=None, context_window=None, on_usage: OnUsage | None = None
) -> Agent:
    return build_configured_agent(
        settings,
        name="web_search_agent",
        instructions="You are a web research specialist. Search and fetch sources, then return a concise answer with useful source details.",
        tools=[duckduckgo_search_tool(), web_fetch_tool()],
        tracker=tracker,
        context_window=context_window,
        on_usage=on_usage,
    )


def build_custom_tools_agent(
    settings: AgentSettings, *, tracker=None, context_window=None, on_usage: OnUsage | None = None
) -> Agent:
    return build_configured_agent(
        settings,
        name="custom_tools_agent",
        instructions="You are a custom-tools specialist. Use the available project tool when it helps answer the request, then reply concisely.",
        tools=[Tool(hello_world)],
        tracker=tracker,
        context_window=context_window,
        on_usage=on_usage,
    )
