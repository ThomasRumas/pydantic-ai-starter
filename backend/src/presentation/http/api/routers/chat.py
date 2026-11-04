"""Chat streaming endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.responses import Response

from src.application.chat import PrepareChatAgent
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


def create_chat_router() -> APIRouter:
    router = APIRouter()

    @router.post("/chat")
    async def chat(
        request: Request,
        configuration: ConfigurationDep,
        session_id: SessionIdDep,
        session_store: SessionStoreDep,
        agent_builder: AgentBuilderDep,
        tracker_factory: RunTrackerFactoryDep,
    ) -> Response:
        broker = DelegationBroker()
        request.state.delegation_broker = broker
        agent, on_complete = PrepareChatAgent(
            configuration,
            session_store=session_store,
            agent_builder=agent_builder,
            tracker_factory=tracker_factory,
        ).execute(session_id, specialist_event_sink=broker.publish)
        return await DelegationVercelAIAdapter.dispatch_request(
            request,
            agent=agent,
            sdk_version=6,
            on_complete=on_complete,
        )

    return router
