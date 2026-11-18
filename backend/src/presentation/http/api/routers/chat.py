"""Chat streaming endpoint."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Request
from pydantic_ai import Agent
from starlette.responses import Response

from src.application.chat import PrepareChatAgent
from src.application.log_context import session_id_var
from src.application.uploads import GuardChatUploads
from src.presentation.http.dependencies import (
    AgentBuilderDep,
    ConfigurationDep,
    MaxUploadBytesDep,
    ModelCatalogDep,
    RunObserverFactoryDep,
    SessionIdDep,
    SessionStoreDep,
)
from src.presentation.http.streaming.vercel import (
    DelegationBroker,
    DelegationVercelAIAdapter,
    session_metrics_chunk,
)


async def _chat_payload(request: Request) -> object:
    """Peek the chat body once (Starlette caches it); the SDK adapter still validates it itself."""
    try:
        return await request.json()
    except ValueError:
        return None


def _model_choice(payload: object) -> str | None:
    model = payload.get("model") if isinstance(payload, dict) else None
    return model if isinstance(model, str) and model else None


def _agent_model_choices(payload: object) -> dict[str, str]:
    choices = payload.get("agent_models") if isinstance(payload, dict) else None
    if not isinstance(choices, dict):
        return {}
    return {
        name: model
        for name, model in choices.items()
        if isinstance(name, str) and isinstance(model, str) and model
    }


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
        model_catalog: ModelCatalogDep,
        max_upload_bytes: MaxUploadBytesDep,
    ) -> Response:
        session_id_var.set(session_id)
        broker = DelegationBroker()
        request.state.delegation_broker = broker
        payload = await _chat_payload(request)
        GuardChatUploads(max_upload_bytes).execute(payload)
        agent, observer = await PrepareChatAgent(
            configuration,
            session_store=session_store,
            agent_builder=agent_builder,
            tracker_factory=tracker_factory,
            model_catalog=model_catalog,
        ).execute(
            session_id,
            specialist_event_sink=broker.publish,
            model_override=_model_choice(payload),
            agent_models=_agent_model_choices(payload),
        )
        return await DelegationVercelAIAdapter.dispatch_request(
            request,
            agent=cast(Agent[object, str], agent),
            sdk_version=6,
            on_complete=session_metrics_chunk(observer),
        )

    return router
