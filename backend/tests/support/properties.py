"""Hypothesis strategies over the delegation events the domain gate and the browser boundary share."""

from __future__ import annotations

from hypothesis import strategies as st
from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, DelegationEventKind, ToolState

SPECIALIST_ROLES = (AgentRole.WEB_RESEARCH, AgentRole.SHOPPING)
TOOL_STATES = tuple(ToolState)
UNTRUSTED_NAME = st.text(min_size=1, max_size=8)


def _event_for(kind: DelegationEventKind):
    """One kind's valid event: fields are generated in shapes the domain invariants accept."""

    if kind is DelegationEventKind.START:
        return st.tuples(
            st.sampled_from(SPECIALIST_ROLES),
            UNTRUSTED_NAME,
            UNTRUSTED_NAME,
            st.integers(1, 1_048_576),
        ).map(lambda v: DelegationEvent(v[0], v[1], kind, model=v[2], context_size=v[3]))
    if kind is DelegationEventKind.TEXT:
        return st.tuples(
            st.sampled_from(SPECIALIST_ROLES),
            UNTRUSTED_NAME,
            st.text(min_size=1, max_size=16),
        ).map(lambda v: DelegationEvent(v[0], v[1], kind, text=v[2]))
    if kind is DelegationEventKind.TOOL:
        return st.tuples(
            st.sampled_from(SPECIALIST_ROLES),
            UNTRUSTED_NAME,
            UNTRUSTED_NAME,
            UNTRUSTED_NAME,
            st.sampled_from(TOOL_STATES),
        ).map(
            lambda v: DelegationEvent(
                v[0], v[1], kind, tool_name=v[2], tool_call_id=v[3], tool_state=v[4]
            )
        )
    return st.tuples(
        st.sampled_from(SPECIALIST_ROLES),
        UNTRUSTED_NAME,
        st.integers(0, 1000),
        st.integers(0, 1000),
        st.integers(0, 1000),
    ).map(
        lambda v: DelegationEvent(
            v[0],
            v[1],
            kind,
            input_tokens=v[2],
            output_tokens=v[3],
            cache_read_tokens=v[4],
            total_tokens=v[2] + v[3],
        )
    )


def delegation_events():
    """Valid domain events across every kind."""

    return st.one_of(*(_event_for(kind) for kind in DelegationEventKind))


def provider_json(max_leaves: int = 10) -> st.SearchStrategy[object]:
    """Any JSON document a non-conforming provider might answer at /models."""

    leaves = st.none() | st.booleans() | st.integers() | st.text(max_size=8)
    return st.recursive(
        leaves,
        lambda children: (
            st.lists(children, max_size=4)
            | st.dictionaries(st.text(max_size=8), children, max_size=4)
        ),
        max_leaves=max_leaves,
    )


def untrusted_event_kwargs():
    """Field sets broken by construction, so the domain gate has to reject each one."""

    return st.one_of(
        st.just(
            {
                "specialist": AgentRole.ORCHESTRATOR,
                "invocation_id": "invocation",
                "kind": DelegationEventKind.TEXT,
                "text": "answer",
            }
        ),
        st.just(
            {
                "specialist": AgentRole.WEB_RESEARCH,
                "invocation_id": "",
                "kind": DelegationEventKind.TEXT,
                "text": "answer",
            }
        ),
        st.integers(0, 9).map(
            lambda n: {
                "specialist": AgentRole.WEB_RESEARCH,
                "invocation_id": "invocation",
                "kind": DelegationEventKind.COMPLETE,
                "input_tokens": n,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "total_tokens": n + 1,
            }
        ),
        st.just(
            {
                "specialist": AgentRole.WEB_RESEARCH,
                "invocation_id": "invocation",
                "kind": DelegationEventKind.TEXT,
            }
        ),
        st.just(
            {
                "specialist": AgentRole.WEB_RESEARCH,
                "invocation_id": "invocation",
                "kind": DelegationEventKind.TOOL,
            }
        ),
        st.just(
            {
                "specialist": AgentRole.WEB_RESEARCH,
                "invocation_id": "invocation",
                "kind": DelegationEventKind.START,
                "model": "model",
                "context_size": 1,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "total_tokens": 0,
            }
        ),
    )
