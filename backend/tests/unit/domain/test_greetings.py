from hypothesis import given
from hypothesis import strategies as st
from src.domain.greetings import greet
from src.infrastructure.agents.tools import hello_world


@given(name=st.text(max_size=200))
def test_greeting_is_well_formed(name: str) -> None:
    assert greet(name) == f"Hello, {name}!"


@given(name=st.text(max_size=200))
def test_agent_tool_uses_domain_behavior(name: str) -> None:
    assert hello_world(name) == greet(name)
