"""SSE contract: frames and payload events come from the SDK encoder, never hand-built."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from src.presentation.http.streaming.vercel import DelegationVercelAIAdapter


def _adapter() -> DelegationVercelAIAdapter:
    adapter = object.__new__(DelegationVercelAIAdapter)
    adapter.run_input = VercelAIAdapter.build_run_input(
        json.dumps(
            {
                "trigger": "submit-message",
                "id": "conversation-1",
                "messages": [
                    {
                        "role": "user",
                        "parts": [{"type": "text", "text": "hi"}],
                        "id": "message-1",
                    }
                ],
            }
        ).encode()
    )
    adapter.accept = None
    adapter.sdk_version = 6
    adapter.server_message_id = None
    return adapter


def test_sse_frames_are_encoded_by_the_sdk() -> None:
    metrics = {
        "input_tokens": 1,
        "output_tokens": 2,
        "cache_read_tokens": 0,
        "total_tokens": 3,
    }

    async def chunk_stream() -> AsyncIterator[DataChunk]:
        for _ in range(2):
            yield DataChunk(type="data-session-metrics", data=metrics)

    response = _adapter().streaming_response(chunk_stream())
    assert response.media_type == "text/event-stream"

    async def collect() -> str:
        parts: list[str] = []
        async for part in response.body_iterator:
            if isinstance(part, str):
                parts.append(part)
            else:
                parts.append(bytes(part).decode())
        return "".join(parts)

    body = asyncio.run(collect())
    frames = body.split("\n\n")
    assert frames[-1] == ""
    assert all(frame.startswith("data: ") for frame in frames[:-1])
    assert len(frames[:-1]) == 2
    payload = json.loads(frames[0].removeprefix("data: "))
    assert payload["type"] == "data-session-metrics"
    assert payload["data"] == metrics
