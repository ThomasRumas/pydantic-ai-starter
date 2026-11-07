"""Application ports: framework-free contracts every use case collaborates through."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from src.domain.agents import AgentSettings
from src.domain.delegation import DelegationEvent
from src.domain.metrics import SessionMetrics
from src.domain.model_info import ModelMetadata
from src.domain.run import RunOutcome


class SessionMetricsStore(Protocol):
    def get_or_create(self, session_id: str) -> SessionMetrics: ...


class RunObserver(Protocol):
    def observe(self) -> RunOutcome: ...


class RunObserverFactory(Protocol):
    def __call__(self, session: SessionMetrics) -> RunObserver: ...


class AgentBuilder(Protocol):
    def __call__(
        self,
        settings: AgentSettings,
        *,
        web_search_settings: AgentSettings,
        custom_tools_settings: AgentSettings,
        tracker: RunObserver | None = None,
        context_window: int | None = None,
        specialist_event_sink: Callable[[DelegationEvent], Awaitable[None]] | None = None,
    ) -> object: ...


class ModelCatalog(Protocol):
    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]: ...


class UsageValues(Protocol):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    total_tokens: int


class UsageOperations(Protocol):
    def incr(self, other: object) -> None: ...


class ParentContext(Protocol):
    usage: object


class SpecialistResult(Protocol):
    output: str


class Specialist(Protocol):
    async def run(
        self,
        prompt: str,
        *,
        usage: object,
        event_stream_handler: Callable[..., Awaitable[None]] | None = None,
    ) -> SpecialistResult: ...
