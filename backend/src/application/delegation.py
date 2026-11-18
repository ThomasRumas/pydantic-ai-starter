"""Framework-neutral specialist delegation workflow."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import cast

from src.application.log_context import agent_var
from src.application.ports import ParentContext, UsageOperations, UsageValues
from src.application.progress import EventSink, StepReporter
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent, DelegationEventKind

logger = logging.getLogger(__name__)

InvocationIdFactory = Callable[[], str]
CancellationPredicate = Callable[[BaseException], bool]


async def delegate_to_specialist[T](
    parent_context: object,
    role: AgentRole,
    settings: AgentSettings,
    sink: EventSink | None,
    run: Callable[[StepReporter, object], Awaitable[T]],
    *,
    usage_factory: Callable[[], object],
    invocation_id_factory: InvocationIdFactory,
    is_cancelled: CancellationPredicate,
) -> T:
    """Run one specialist pipeline and emit a complete lifecycle for its invocation.

    `run` receives the step reporter and the usage every helper agent of the pipeline must feed.
    """
    invocation_id = invocation_id_factory()
    usage = usage_factory()
    token = agent_var.set(role.value)
    started = time.monotonic()
    logger.info(
        "agent.started agent=%s invocation_id=%s model=%s", role, invocation_id, settings.model
    )
    await _publish(
        sink,
        DelegationEvent(
            role,
            invocation_id,
            DelegationEventKind.START,
            model=settings.model,
            context_size=settings.context_window,
        ),
    )
    try:
        result = await run(StepReporter(role, invocation_id, sink), usage)
    except BaseException as error:
        cancelled = is_cancelled(error)
        kind = DelegationEventKind.CANCELLED if cancelled else DelegationEventKind.FAILED
        if cancelled:
            logger.info("agent.cancelled agent=%s invocation_id=%s", role, invocation_id)
        else:
            logger.error(
                "agent.failed agent=%s invocation_id=%s error=%s",
                role,
                invocation_id,
                type(error).__name__,
            )
        await _publish(
            sink,
            _terminal(role, invocation_id, kind, usage, detail=None if cancelled else str(error)),
        )
        raise
    else:
        logger.info(
            "agent.completed agent=%s invocation_id=%s duration_ms=%d",
            role,
            invocation_id,
            int((time.monotonic() - started) * 1000),
        )
        await _publish(sink, _terminal(role, invocation_id, DelegationEventKind.COMPLETE, usage))
        return result
    finally:
        context = cast(ParentContext, parent_context)
        cast(UsageOperations, context.usage).incr(usage)
        agent_var.reset(token)


async def _publish(sink: EventSink | None, event: DelegationEvent) -> None:
    if sink is not None:
        await sink(event)


def _terminal(
    role: AgentRole,
    invocation_id: str,
    kind: DelegationEventKind,
    usage: object,
    *,
    detail: str | None = None,
) -> DelegationEvent:
    values = cast(UsageValues, usage)
    return DelegationEvent(
        role,
        invocation_id,
        kind,
        detail=detail,
        input_tokens=values.input_tokens,
        output_tokens=values.output_tokens,
        cache_read_tokens=values.cache_read_tokens,
        total_tokens=values.total_tokens,
    )
