"""Application ports: framework-free contracts every use case collaborates through."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Protocol

from src.application.progress import StepReporter
from src.domain.agents import AgentSettings
from src.domain.delegation import DelegationEvent
from src.domain.logs import LogEntry
from src.domain.metrics import SessionMetrics
from src.domain.model_info import ModelMetadata
from src.domain.pages import Page
from src.domain.questions import Questionnaire
from src.domain.research import SearchOutcome, Source
from src.domain.run import RunOutcome
from src.domain.shopping import Offer, ProductPlan, Ranking
from src.domain.travel import TravelResult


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
        web_research_settings: AgentSettings,
        shopping_settings: AgentSettings,
        travel_settings: AgentSettings,
        tracker: RunObserver | None = None,
        context_window: int | None = None,
        specialist_event_sink: Callable[[DelegationEvent], Awaitable[None]] | None = None,
    ) -> object: ...


class ModelCatalog(Protocol):
    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]: ...


class WebSearch(Protocol):
    async def search(self, query: str, limit: int) -> SearchOutcome:
        """Deduplicated hits plus the engines that did not answer; raises WebSearchUnavailableError when the engine is down."""
        ...


class PageReader(Protocol):
    async def fetch(self, url: str, query: str) -> Page:
        """The page, unsuccessful when it cannot be read. Nothing is cached: prices and stock change."""
        ...

    async def crawl_site(self, url: str, query: str) -> list[Page]:
        """Bounded crawl of the site of `url`, following the links most relevant to `query`."""
        ...


class WebSynthesizer(Protocol):
    async def synthesize(self, question: str, sources: Sequence[Source], usage: object) -> str: ...


class ShoppingPlanner(Protocol):
    async def plan(
        self, need: str, budget: float | None, context: str, usage: object
    ) -> ProductPlan: ...


class OfferExtractor(Protocol):
    async def extract(
        self, markdown: str, url: str, merchant: str, usage: object
    ) -> Offer | None: ...


class OfferRanker(Protocol):
    async def rank(self, need: str, offers: Sequence[Offer], usage: object) -> Ranking: ...


class QuestionWriter(Protocol):
    async def write(self, known: str, missing: str, usage: object) -> Questionnaire:
        """A bounded form that asks for `missing`; raises InvalidQuestionnaireError when it cannot."""
        ...


class TravelPlanner(Protocol):
    async def plan(self, request: str, reporter: StepReporter, usage: object) -> TravelResult:
        """Propose a trip from live travel data; never raises when the travel service is down."""
        ...


class LogSubscription(Protocol):
    history: list[LogEntry]

    def __aiter__(self) -> AsyncIterator[LogEntry]: ...

    def close(self) -> None: ...


class LogStream(Protocol):
    def subscribe(self, history: int) -> LogSubscription: ...


class UsageValues(Protocol):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    total_tokens: int


class UsageOperations(Protocol):
    def incr(self, other: object) -> None: ...


class ParentContext(Protocol):
    usage: object
