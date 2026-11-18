import pytest
from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, DelegationEventKind, ToolState


def test_text_event_has_text_only() -> None:
    event = DelegationEvent(
        AgentRole.WEB_RESEARCH, "invocation", DelegationEventKind.TEXT, text="answer"
    )
    assert event.text == "answer"


def test_terminal_event_requires_consistent_usage() -> None:
    with pytest.raises(ValueError):
        DelegationEvent(
            AgentRole.WEB_RESEARCH,
            "invocation",
            DelegationEventKind.COMPLETE,
            input_tokens=1,
            output_tokens=2,
            cache_read_tokens=0,
            total_tokens=99,
        )


def test_tool_event_requires_tool_fields() -> None:
    with pytest.raises(ValueError):
        DelegationEvent(AgentRole.WEB_RESEARCH, "invocation", DelegationEventKind.TOOL)
    event = DelegationEvent(
        AgentRole.WEB_RESEARCH,
        "invocation",
        DelegationEventKind.TOOL,
        tool_name="search",
        tool_call_id="call-1",
        tool_state=ToolState.INPUT_AVAILABLE,
    )
    assert event.tool_name == "search"
