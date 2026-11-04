import asyncio

from src.application.chat import PrepareChat, PrepareChatAgent
from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore


def test_prepare_chat_resolves_all_agent_roles() -> None:
    defaults = AgentSettings("key", "https://api.example/v1", "default")
    search = AgentSettingsOverride(model="search")
    plan = PrepareChat(AgentConfiguration(defaults, {AgentRole.WEB_SEARCH: search})).execute()
    assert plan.orchestrator == defaults
    assert plan.web_search.model == "search"
    assert plan.web_search.api_key == defaults.api_key
    assert plan.custom_tools == defaults


def _prepare_agent(with_session: bool) -> tuple[object, list[dict], object | None]:
    settings = AgentSettings("key", "https://api.example/v1", "default", 64_000)
    calls: list[dict] = []

    def builder(settings, **kwargs):
        calls.append({"settings": settings, **kwargs})
        return object()

    async def sink(_event) -> None:
        return None

    agent, on_complete = PrepareChatAgent(
        AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
    ).execute(
        "019ba8f9-7c1e-4f6a-9d0e-55f9d9b0f4c2" if with_session else None,
        specialist_event_sink=sink,
    )
    return agent, calls, on_complete


def test_prepare_chat_agent_omits_tracker_without_session_id() -> None:
    _agent, calls, on_complete = _prepare_agent(with_session=False)
    assert len(calls) == 1
    assert "tracker" not in calls[0]
    assert "context_window" not in calls[0]
    assert on_complete is None


def test_prepare_chat_agent_wires_tracker_and_metrics_with_session_id() -> None:
    _agent, calls, on_complete = _prepare_agent(with_session=True)
    assert len(calls) == 1
    assert calls[0]["settings"].model == "default"
    assert "tracker" in calls[0]
    assert calls[0]["context_window"] == 64_000
    assert on_complete is not None

    async def _drain(callback) -> list:
        return [chunk async for chunk in callback(None)]

    chunks = asyncio.run(_drain(on_complete))
    assert [chunk.type for chunk in chunks] == ["data-session-metrics"]
    assert set(chunks[0].data) == {
        "input_tokens",
        "output_tokens",
        "cache_read_tokens",
        "total_tokens",
    }
