"""Framework-neutral specialist delegation workflow."""

from __future__ import annotations

from collections.abc import AsyncIterable, Awaitable, Callable
from typing import Protocol, cast

from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent, DelegationEventKind

EventSink = Callable[[DelegationEvent], Awaitable[None]]
EventMapper = Callable[[AgentRole, str, object], DelegationEvent | None]
InvocationIdFactory = Callable[[], str]
CancellationPredicate = Callable[[BaseException], bool]


class UsageValues(Protocol):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    total_tokens: int


class UsageOperations(Protocol):
    def incr(self, other: object) -> None: ...


class ParentContext(Protocol):
    usage: object


class SpecialistResult(Protocol):
    output: str


class Specialist(Protocol):
    async def run(
        self,
        prompt: str,
        *,
        usage: object,
        event_stream_handler: Callable[..., Awaitable[None]] | None = None,
    ) -> SpecialistResult: ...


async def delegate_to_specialist(
    parent_context: object,
    prompt: str,
    specialist: object,
    role: AgentRole,
    settings: AgentSettings,
    sink: EventSink | None,
    *,
    usage_factory: Callable[[], object],
    invocation_id_factory: InvocationIdFactory,
    is_cancelled: CancellationPredicate,
    map_event: EventMapper,
) -> str:
    """Run one specialist and emit a complete lifecycle for its invocation."""
    invocation_id = invocation_id_factory()
    usage = usage_factory()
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

    async def forward(_context: object, events: AsyncIterable[object]) -> None:
        if sink is None:
            return
        async for event in events:
            mapped = map_event(role, invocation_id, event)
            if mapped is not None:
                await sink(mapped)

    try:
        result = await cast(Specialist, specialist).run(
            prompt,
            usage=usage,
            event_stream_handler=forward if sink is not None else None,
        )
    except BaseException as error:
        kind = DelegationEventKind.CANCELLED if is_cancelled(error) else DelegationEventKind.FAILED
        await _publish(
            sink,
            _terminal(
                role,
                invocation_id,
                kind,
                usage,
                detail=None if kind is DelegationEventKind.CANCELLED else str(error),
            ),
        )
        raise
    else:
        await _publish(sink, _terminal(role, invocation_id, DelegationEventKind.COMPLETE, usage))
        return result.output
    finally:
        context = cast(ParentContext, parent_context)
        cast(UsageOperations, context.usage).incr(usage)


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
