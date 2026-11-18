"""Step reporting for specialist pipelines: each step is logged and shown in the delegation panel."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, DelegationEventKind, ToolState

logger = logging.getLogger(__name__)

EventSink = Callable[[DelegationEvent], Awaitable[None]]


class StepReporter:
    """Reports the named steps (search, read pages, one merchant...) of one specialist invocation."""

    def __init__(self, role: AgentRole, invocation_id: str, sink: EventSink | None = None) -> None:
        self._role = role
        self._invocation_id = invocation_id
        self._sink = sink
        self._count = 0

    async def _emit(self, call_id: str, name: str, state: ToolState, detail: str | None) -> None:
        if self._sink is not None:
            await self._sink(
                DelegationEvent(
                    self._role,
                    self._invocation_id,
                    DelegationEventKind.TOOL,
                    tool_name=name,
                    tool_call_id=call_id,
                    tool_state=state,
                    detail=detail,
                )
            )

    @asynccontextmanager
    async def step(self, name: str, detail: str | None = None) -> AsyncGenerator[None]:
        self._count += 1
        call_id = f"{self._invocation_id}:{self._count}"
        started = time.monotonic()
        logger.info("agent.step_started agent=%s step=%s detail=%s", self._role, name, detail)
        await self._emit(call_id, name, ToolState.INPUT_AVAILABLE, detail)
        try:
            yield
        except BaseException as error:
            logger.warning(
                "agent.step_failed agent=%s step=%s error=%s",
                self._role,
                name,
                type(error).__name__,
            )
            await self._emit(call_id, name, ToolState.OUTPUT_ERROR, str(error) or repr(error))
            raise
        elapsed_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "agent.step_completed agent=%s step=%s duration_ms=%d", self._role, name, elapsed_ms
        )
        await self._emit(call_id, name, ToolState.OUTPUT_AVAILABLE, None)
