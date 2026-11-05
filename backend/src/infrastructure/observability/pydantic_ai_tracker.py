"""Pydantic AI hooks that collect framework-neutral metrics."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic_ai import AgentRunResult, RunContext, ToolDefinition
from pydantic_ai.capabilities import (
    Hooks,
    ValidatedToolArgs,
    WrapModelRequestHandler,
    WrapRunHandler,
    WrapToolExecuteHandler,
)
from pydantic_ai.messages import ModelResponse, ModelResponsePart, ToolCallPart
from pydantic_ai.models import ModelRequestContext

from src.domain.metrics import (
    ModelTurnMetrics,
    RunMetrics,
    SessionMetrics,
    ToolCallMetrics,
)
from src.domain.run import RunOutcome


@dataclass(slots=True)
class ModelTurnCompleted:
    turn: ModelTurnMetrics
    parts: Sequence[ModelResponsePart]


@dataclass(slots=True)
class ToolCallCompleted:
    call: ToolCallMetrics


@dataclass(slots=True)
class RunFinished:
    metrics: RunMetrics


RunEvent = ModelTurnCompleted | ToolCallCompleted | RunFinished
EventListener = Callable[[RunEvent], None]


class RunTracker:
    """Adapt Pydantic AI lifecycle hooks to domain metrics."""

    def __init__(
        self, *, on_event: EventListener | None = None, session: SessionMetrics | None = None
    ) -> None:
        self.current: RunMetrics | None = None
        self.session = session or SessionMetrics()
        self._run_start = 0.0
        self._listeners = [on_event] if on_event is not None else []

    def _emit(self, event: RunEvent) -> None:
        for listener in self._listeners:
            listener(event)

    def reset_session(self) -> None:
        self.current = None
        self.session = SessionMetrics()

    def observe(self) -> RunOutcome:
        """Report the session this tracker observed, framework-free."""
        return RunOutcome(self.session)

    def _record_session(self, metrics: RunMetrics) -> None:
        self.session.add(metrics)

    def build_hooks(self) -> Hooks:
        hooks = Hooks()

        @hooks.on.run
        async def track_run(
            ctx: RunContext[Any], *, handler: WrapRunHandler
        ) -> AgentRunResult[Any]:
            metrics = RunMetrics()
            self.current = metrics
            start = self._run_start = time.monotonic()
            try:
                result = await handler()
            except BaseException:
                metrics.total_duration_s = time.monotonic() - start
                self._record_session(metrics)
                raise
            metrics.total_duration_s = time.monotonic() - start
            self._record_session(metrics)
            self._emit(RunFinished(metrics))
            return result

        @hooks.on.model_request
        async def track_model_request(
            ctx: RunContext[Any],
            *,
            request_context: ModelRequestContext,
            handler: WrapModelRequestHandler,
        ) -> ModelResponse:
            start = time.monotonic()
            response = await handler(request_context)
            metrics = self.current
            if metrics is not None:
                turn = ModelTurnMetrics(
                    index=len(metrics.model_turns) + 1,
                    input_tokens=response.usage.input_tokens,
                    output_tokens=response.usage.output_tokens,
                    started_at_s=start - self._run_start,
                    duration_s=time.monotonic() - start,
                    model_name=response.model_name,
                    cache_read_tokens=response.usage.cache_read_tokens,
                )
                metrics.model_turns.append(turn)
                self._emit(ModelTurnCompleted(turn, response.parts))
            return response

        @hooks.on.tool_execute
        async def track_tool_execute(
            ctx: RunContext[Any],
            *,
            call: ToolCallPart,
            tool_def: ToolDefinition,
            args: ValidatedToolArgs,
            handler: WrapToolExecuteHandler,
        ) -> object:
            start = time.monotonic()
            result = await handler(args)
            metrics = self.current
            if metrics is not None:
                tool_call = ToolCallMetrics(
                    index=len(metrics.tool_calls) + 1,
                    name=call.tool_name,
                    arguments=dict(args),
                    result=result,
                    started_at_s=start - self._run_start,
                    duration_s=time.monotonic() - start,
                )
                metrics.tool_calls.append(tool_call)
                self._emit(ToolCallCompleted(tool_call))
            return result

        return hooks
