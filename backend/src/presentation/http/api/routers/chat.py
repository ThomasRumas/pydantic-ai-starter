"""Chat streaming endpoint."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Request
from pydantic_ai import Agent
from starlette.responses import Response

from src.application.chat import PrepareChatAgent
from src.presentation.http.dependencies import (
    AgentBuilderDep,
    ConfigurationDep,
    RunObserverFactoryDep,
    SessionIdDep,
    SessionStoreDep,
)
from src.presentation.http.streaming.vercel import (
    DelegationBroker,
    DelegationVercelAIAdapter,
    session_metrics_chunk,
)


async def _model_override(request: Request) -> str | None:
    """Peek the optional chat-body model choice; the SDK adapter still validates the body itself."""
    try:
        payload = await request.json()
    except ValueError:
        return None
    model = payload.get("model") if isinstance(payload, dict) else None
    return model if isinstance(model, str) and model else None


def create_chat_router() -> APIRouter:
    router = APIRouter()

    @router.post("/chat")
    async def chat(
        request: Request,
        configuration: ConfigurationDep,
        session_id: SessionIdDep,
        session_store: SessionStoreDep,
        agent_builder: AgentBuilderDep,
        tracker_factory: RunObserverFactoryDep,
    ) -> Response:
        broker = DelegationBroker()
        request.state.delegation_broker = broker
        agent, observer = PrepareChatAgent(
            configuration,
            session_store=session_store,
            agent_builder=agent_builder,
            tracker_factory=tracker_factory,
        ).execute(
            session_id,
            specialist_event_sink=broker.publish,
            model_override=await _model_override(request),
        )
        return await DelegationVercelAIAdapter.dispatch_request(
            request,
            agent=cast(Agent[object, str], agent),
            sdk_version=6,
            on_complete=session_metrics_chunk(observer),
        )

    return router
