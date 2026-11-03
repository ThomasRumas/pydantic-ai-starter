"""Chat preparation use case."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from pydantic_ai.capabilities import Hooks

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
