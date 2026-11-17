"""Chat preparation use case."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace

from src.application.configuration import ConfigurationResolver
from src.application.ports import (
    AgentBuilder,
    ModelCatalog,
    RunObserver,
    RunObserverFactory,
    SessionMetricsStore,
)
from src.domain.agents import AgentConfiguration, AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent
from src.domain.errors import InvalidModelSelectionError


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
    tracker_factory: RunObserverFactory
    model_catalog: ModelCatalog

    async def execute(
        self,
        session_id: str | None,
        *,
        specialist_event_sink: Callable[[DelegationEvent], Awaitable[None]],
        model_override: str | None = None,
    ) -> tuple[object, RunObserver | None]:
        plan = PrepareChat(self.configuration).execute()
        orchestrator = plan.orchestrator
        if model_override:
            available = {model.name for model in await self.model_catalog.discover(orchestrator)}
            if model_override not in available:
                raise InvalidModelSelectionError(
                    f'model "{model_override}" is not available from the orchestrator provider'
                )
            orchestrator = replace(orchestrator, model=model_override)
        tracker = (
            self.tracker_factory(self.session_store.get_or_create(session_id))
            if session_id
            else None
        )
        if tracker is not None:
            return (
                self.agent_builder(
                    orchestrator,
                    web_search_settings=plan.web_search,
                    custom_tools_settings=plan.custom_tools,
                    specialist_event_sink=specialist_event_sink,
                    tracker=tracker,
                    context_window=orchestrator.context_window,
                ),
                tracker,
            )
        return (
            self.agent_builder(
                orchestrator,
                web_search_settings=plan.web_search,
                custom_tools_settings=plan.custom_tools,
                specialist_event_sink=specialist_event_sink,
            ),
            None,
        )
