from src.application.chat import PrepareChat, PrepareChatAgent
from src.application.ports import RunObserver
from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)
from src.domain.run import RunOutcome
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore

SESSION_ID = "019ba8f9-7c1e-4f6a-9d0e-55f9d9b0f4c2"


def test_prepare_chat_resolves_all_agent_roles() -> None:
    defaults = AgentSettings("key", "https://api.example/v1", "default")
    search = AgentSettingsOverride(model="search")
    plan = PrepareChat(AgentConfiguration(defaults, {AgentRole.WEB_SEARCH: search})).execute()
    assert plan.orchestrator == defaults
    assert plan.web_search.model == "search"
    assert plan.web_search.api_key == defaults.api_key
    assert plan.custom_tools == defaults


def _prepare_agent(with_session: bool, store: InMemorySessionMetricsStore) -> tuple[object, list[dict], RunObserver | None]:
    settings = AgentSettings("key", "https://api.example/v1", "default", 64_000)
    calls: list[dict] = []

    def builder(settings, **kwargs):
        calls.append({"settings": settings, **kwargs})
        return object()

    async def sink(_event) -> None:
        return None

    agent, observer = PrepareChatAgent(
        AgentConfiguration(settings),
        session_store=store,
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
    ).execute(
        SESSION_ID if with_session else None,
        specialist_event_sink=sink,
    )
    return agent, calls, observer


def test_prepare_chat_agent_omits_observer_without_session_id() -> None:
    _agent, calls, observer = _prepare_agent(with_session=False, store=InMemorySessionMetricsStore())
    assert len(calls) == 1
    assert "tracker" not in calls[0]
    assert "context_window" not in calls[0]
    assert observer is None


def test_prepare_chat_agent_returns_the_framework_neutral_observer() -> None:
    _agent, calls, observer = _prepare_agent(with_session=True, store=InMemorySessionMetricsStore())
    assert len(calls) == 1
    assert calls[0]["settings"].model == "default"
    assert calls[0]["tracker"] is observer
    assert calls[0]["context_window"] == 64_000
    assert observer is not None

    outcome = observer.observe()
    assert isinstance(outcome, RunOutcome)
    assert outcome.session.total_tokens == 0


def test_prepare_chat_agent_observer_shares_the_stored_session_metrics() -> None:
    store = InMemorySessionMetricsStore()
    _agent, _calls, observer = _prepare_agent(with_session=True, store=store)
    assert observer is not None
    observed = observer.observe().session
    assert observed is store.get_or_create(SESSION_ID)
    observed.input_tokens += 7  # counters mutate while the run is streaming
    assert observer.observe().session.input_tokens == 7
