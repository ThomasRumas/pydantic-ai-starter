"""Hypothesis properties over the delegation boundary: untrusted fields must not reach the wire."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from src.domain.delegation import DelegationEvent, DelegationEventKind
from src.presentation.http.streaming.schemas import DelegatedSpecialistEvent

from tests.support.properties import delegation_events, untrusted_event_kwargs

TERMINAL_KINDS = {
    DelegationEventKind.COMPLETE,
    DelegationEventKind.FAILED,
    DelegationEventKind.CANCELLED,
}


@settings(max_examples=25, deadline=None)
@given(event=delegation_events())
def test_boundary_mapping_preserves_identity_and_usage(event: DelegationEvent) -> None:
    mapped = DelegatedSpecialistEvent.from_domain(event)
    assert mapped.specialist == event.specialist.value
    assert mapped.invocation_id == event.invocation_id
    assert mapped.event == event.kind.value
    assert mapped.model == (event.model if event.kind is DelegationEventKind.START else None)
    if event.kind in TERMINAL_KINDS:
        assert mapped.input_tokens is not None
        assert mapped.output_tokens is not None
        assert mapped.total_tokens == mapped.input_tokens + mapped.output_tokens
    else:
        assert mapped.total_tokens is None
    # the wire payload re-validates: the boundary model is the only gate the browser sees
    DelegatedSpecialistEvent(**mapped.model_dump(exclude_none=True))


@settings(max_examples=25, deadline=None)
@given(parts=untrusted_event_kwargs())
def test_domain_gate_rejects_untrusted_event_fields(parts: dict) -> None:
    with pytest.raises(ValueError):
        DelegationEvent(**parts)
