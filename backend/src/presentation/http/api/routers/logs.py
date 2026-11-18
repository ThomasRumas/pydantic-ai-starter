"""Backend logs feed over a WebSocket."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.application.logs import StreamLogs
from src.presentation.http.api.schemas.logs import LogEntryMessage
from src.presentation.http.dependencies import LogStreamDep


def create_logs_router() -> APIRouter:
    router = APIRouter()

    @router.websocket("/logs/ws")
    async def stream_logs(websocket: WebSocket, log_stream: LogStreamDep) -> None:
        await websocket.accept()

        async def pump() -> None:
            async for entry in StreamLogs(log_stream).execute():
                await websocket.send_text(LogEntryMessage.from_domain(entry).model_dump_json())

        sender = asyncio.create_task(pump())
        try:
            # The client only listens: receiving is how a disconnect is noticed.
            while (await websocket.receive())["type"] != "websocket.disconnect":
                pass
        except WebSocketDisconnect:
            pass
        finally:
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                await sender

    return router
