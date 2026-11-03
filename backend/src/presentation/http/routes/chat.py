"""Chat streaming endpoint."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import cast

from fastapi import APIRouter, Request
from pydantic_ai import Agent
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk
from starlette.responses import Response

from src.application.chat import PrepareChat, RunTracker
from src.presentation.http.dependencies import (
    AgentBuilderDep,
    ConfigurationDep,
    RunTrackerFactoryDep,
    SessionIdDep,
    SessionStoreDep,
)
from src.presentation.http.streaming.vercel import (
    DelegationBroker,
    DelegationVercelAIAdapter,
)

router = APIRouter(tags=["chat"])


@router.post("/chat")
async def chat(
    request: Request,
    configuration: ConfigurationDep,
    session_id: SessionIdDep,
    session_store: SessionStoreDep,
    agent_builder: AgentBuilderDep,
    tracker_factory: RunTrackerFactoryDep,
) -> Response:
    plan = PrepareChat(configuration).execute()
    broker = DelegationBroker()
    request.state.delegation_broker = broker
    tracker = tracker_factory(session_store.get_or_create(session_id)) if session_id else None
    if tracker is not None:
        agent = cast(
            Agent[object, str],
            agent_builder(
                plan.orchestrator,
                web_search_settings=plan.web_search,
                custom_tools_settings=plan.custom_tools,
                specialist_event_sink=broker.publish,
                tracker=tracker,
                context_window=plan.orchestrator.context_window,
            ),
        )
    else:
        agent = cast(
            Agent[object, str],
            agent_builder(
                plan.orchestrator,
                web_search_settings=plan.web_search,
                custom_tools_settings=plan.custom_tools,
                specialist_event_sink=broker.publish,
            ),
        )
    if tracker is None:
        return await DelegationVercelAIAdapter.dispatch_request(request, agent=agent, sdk_version=6)
    return await DelegationVercelAIAdapter.dispatch_request(
        request,
        agent=agent,
        sdk_version=6,
        on_complete=_metrics_chunk(tracker),
    )


def _metrics_chunk(tracker: RunTracker) -> Callable[[object], AsyncIterator[BaseChunk]]:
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
