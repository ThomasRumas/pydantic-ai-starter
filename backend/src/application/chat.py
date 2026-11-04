"""Chat preparation use case."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol, cast

from pydantic_ai import Agent
from pydantic_ai.capabilities import Hooks
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk

from src.application.configuration import ConfigurationResolver
from src.domain.agents import AgentConfiguration, AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent
from src.domain.metrics import SessionMetrics


class SessionMetricsStore(Protocol):
    def get_or_create(self, session_id: str) -> SessionMetrics: ...


class RunTracker(Protocol):
    session: SessionMetrics

    def build_hooks(self) -> Hooks: ...


class AgentBuilder(Protocol):
    def __call__(
        self,
        settings: AgentSettings,
        *,
        web_search_settings: AgentSettings,
        custom_tools_settings: AgentSettings,
        tracker: RunTracker | None = None,
        context_window: int | None = None,
        specialist_event_sink: Callable[[DelegationEvent], Awaitable[None]] | None = None,
    ) -> object: ...


class RunTrackerFactory(Protocol):
    def __call__(self, session: SessionMetrics) -> RunTracker: ...


@dataclass(frozen=True, slots=True)
class ChatPlan:
    orchestrator: AgentSettings
    web_search: AgentSettings
    custom_tools: AgentSettings


@dataclass(frozen=True, slots=True)
class PrepareChat:
    configuration: AgentConfiguration

    def execute(self) -> ChatPlan:
        resolver = ConfigurationResolver(self.configuration)
        return ChatPlan(
            orchestrator=resolver.resolve(AgentRole.ORCHESTRATOR),
            web_search=resolver.resolve(AgentRole.WEB_SEARCH),
            custom_tools=resolver.resolve(AgentRole.CUSTOM_TOOLS),
        )


@dataclass(frozen=True, slots=True)
class PrepareChatAgent:
    configuration: AgentConfiguration
    session_store: SessionMetricsStore
    agent_builder: AgentBuilder
    tracker_factory: RunTrackerFactory

    def execute(
        self,
        session_id: str | None,
        *,
        specialist_event_sink: Callable[[DelegationEvent], Awaitable[None]],
    ) -> tuple[Agent[object, str], Callable[[object], AsyncIterator[BaseChunk]] | None]:
        plan = PrepareChat(self.configuration).execute()
        tracker = (
            self.tracker_factory(self.session_store.get_or_create(session_id))
            if session_id
            else None
        )
        if tracker is not None:
            agent = cast(
                Agent[object, str],
                self.agent_builder(
                    plan.orchestrator,
                    web_search_settings=plan.web_search,
                    custom_tools_settings=plan.custom_tools,
                    specialist_event_sink=specialist_event_sink,
                    tracker=tracker,
                    context_window=plan.orchestrator.context_window,
                ),
            )
            return agent, _session_metrics_chunk(tracker)
        agent = cast(
            Agent[object, str],
            self.agent_builder(
                plan.orchestrator,
                web_search_settings=plan.web_search,
                custom_tools_settings=plan.custom_tools,
                specialist_event_sink=specialist_event_sink,
            ),
        )
        return agent, None


def _session_metrics_chunk(tracker: RunTracker) -> Callable[[object], AsyncIterator[BaseChunk]]:
    async def emit(_result: object) -> AsyncIterator[BaseChunk]:
        session = tracker.session
        yield DataChunk(
            type="data-session-metrics",
            data={
                "input_tokens": session.input_tokens,
                "output_tokens": session.output_tokens,
                "cache_read_tokens": session.cached_tokens,
                "total_tokens": session.total_tokens,
            },
        )

    return emit
