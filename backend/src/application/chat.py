"""Chat preparation use case."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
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
    web_research: AgentSettings
    shopping: AgentSettings
    travel: AgentSettings


@dataclass(frozen=True, slots=True)
class PrepareChat:
    configuration: AgentConfiguration

    def execute(self) -> ChatPlan:
        resolver = ConfigurationResolver(self.configuration)
        return ChatPlan(
            orchestrator=resolver.resolve(AgentRole.ORCHESTRATOR),
            web_research=resolver.resolve(AgentRole.WEB_RESEARCH),
            shopping=resolver.resolve(AgentRole.SHOPPING),
            travel=resolver.resolve(AgentRole.TRAVEL),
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
        agent_models: Mapping[str, str] | None = None,
    ) -> tuple[object, RunObserver | None]:
        plan = PrepareChat(self.configuration).execute()
        selected = self._selected_roles(agent_models, model_override)
        # ChatPlan fields are named after the AgentRole values, so one getattr/replace covers each.
        for role, model in selected.items():
            settings = getattr(plan, role.value)
            available = {m.name for m in await self.model_catalog.discover(settings)}
            if model not in available:
                raise InvalidModelSelectionError(
                    f'agent "{role.value}": model "{model}" is not available from its provider'
                )
            plan = replace(plan, **{role.value: replace(settings, model=model)})
        orchestrator = plan.orchestrator
        tracker = (
            self.tracker_factory(self.session_store.get_or_create(session_id))
            if session_id
            else None
        )
        if tracker is not None:
            return (
                self.agent_builder(
                    orchestrator,
                    web_research_settings=plan.web_research,
                    shopping_settings=plan.shopping,
                    travel_settings=plan.travel,
                    specialist_event_sink=specialist_event_sink,
                    tracker=tracker,
                    context_window=orchestrator.context_window,
                ),
                tracker,
            )
        return (
            self.agent_builder(
                orchestrator,
                web_research_settings=plan.web_research,
                shopping_settings=plan.shopping,
                travel_settings=plan.travel,
                specialist_event_sink=specialist_event_sink,
            ),
            None,
        )

    @staticmethod
    def _selected_roles(
        agent_models: Mapping[str, str] | None, model_override: str | None
    ) -> dict[AgentRole, str]:
        selected: dict[AgentRole, str] = {}
        for name, model in (agent_models or {}).items():
            try:
                selected[AgentRole(name)] = model
            except ValueError:
                continue  # unknown agent names are not selections
        if model_override:
            selected[AgentRole.ORCHESTRATOR] = model_override  # the session-level choice wins
        return selected
