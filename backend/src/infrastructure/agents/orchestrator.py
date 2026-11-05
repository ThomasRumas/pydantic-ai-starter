"""Pydantic AI adapter for the orchestrator agent."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Protocol, cast
from uuid import uuid4

from pydantic_ai import Agent, RunCancelled, RunContext
from pydantic_ai.usage import RunUsage

from src.application.delegation import delegate_to_specialist
from src.application.ports import SpecialistResult
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent
from src.infrastructure.agents.common import OnUsage, build_configured_agent
from src.infrastructure.agents.event_mapping import native_event_to_domain_event
from src.infrastructure.agents.specialists import (
    build_custom_tools_agent,
    build_web_search_agent,
)

INSTRUCTIONS = "You are the orchestration assistant. Delegate web research to the web-search specialist and greetings or project-tool work to the custom-tools specialist. Synthesize their results concisely."
EventSink = Callable[[DelegationEvent], Awaitable[None]]


class Specialist(Protocol):
    async def run(
        self,
        prompt: str,
        *,
        usage: RunUsage,
        event_stream_handler: Callable[..., Awaitable[None]] | None = None,
    ) -> SpecialistResult: ...


def build_orchestrator_agent(
    settings: AgentSettings,
    *,
    tracker=None,
    context_window: int | None = None,
    on_usage: OnUsage | None = None,
    web_search_agent: Specialist | None = None,
    custom_tools_agent: Specialist | None = None,
    web_search_settings: AgentSettings | None = None,
    custom_tools_settings: AgentSettings | None = None,
    specialist_event_sink: EventSink | None = None,
) -> Agent:
    web_settings = web_search_settings or settings
    tools_settings = custom_tools_settings or settings
    web_agent = web_search_agent or build_web_search_agent(
        web_settings, context_window=web_settings.context_window
    )
    tools_agent = custom_tools_agent or build_custom_tools_agent(
        tools_settings, context_window=tools_settings.context_window
    )

    async def delegate_web(ctx: RunContext[Any], prompt: str) -> str:
        return await delegate_to_specialist(
            ctx,
            prompt,
            cast(Specialist, web_agent),
            AgentRole.WEB_SEARCH,
            web_settings,
            specialist_event_sink,
            usage_factory=RunUsage,
            invocation_id_factory=lambda: str(uuid4()),
            is_cancelled=lambda error: isinstance(error, RunCancelled),
            map_event=native_event_to_domain_event,
        )

    async def delegate_tools(ctx: RunContext[Any], prompt: str) -> str:
        return await delegate_to_specialist(
            ctx,
            prompt,
            cast(Specialist, tools_agent),
            AgentRole.CUSTOM_TOOLS,
            tools_settings,
            specialist_event_sink,
            usage_factory=RunUsage,
            invocation_id_factory=lambda: str(uuid4()),
            is_cancelled=lambda error: isinstance(error, RunCancelled),
            map_event=native_event_to_domain_event,
        )

    return build_configured_agent(
        settings,
        name="orchestrator_agent",
        instructions=INSTRUCTIONS,
        tools=[delegate_web, delegate_tools],
        tracker=tracker,
        context_window=context_window,
        on_usage=on_usage,
    )
