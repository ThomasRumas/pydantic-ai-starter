from __future__ import annotations

from datetime import date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.domain.errors import ConfigError
from src.infrastructure.agents import prompts
from src.infrastructure.agents.helpers import (
    EXTRACTOR_PROMPT,
    PLANNER_PROMPT,
    QUESTIONS_PROMPT,
    RANKER_PROMPT,
    SYNTHESIS_PROMPT,
)
from src.infrastructure.agents.orchestrator import ORCHESTRATOR_PROMPT
from src.infrastructure.agents.travel import TRAVEL_PROMPT


@pytest.mark.parametrize(
    "filename",
    [
        ORCHESTRATOR_PROMPT,
        SYNTHESIS_PROMPT,
        PLANNER_PROMPT,
        RANKER_PROMPT,
        EXTRACTOR_PROMPT,
        TRAVEL_PROMPT,
        QUESTIONS_PROMPT,
    ],
)
def test_every_agent_prompt_is_a_non_empty_markdown_file(filename: str) -> None:
    assert filename.endswith(".md")
    assert (prompts.PROMPTS_DIR / filename).is_file()
    assert prompts.load_prompt(filename)


def test_a_missing_prompt_fails_with_its_path() -> None:
    with pytest.raises(ConfigError, match=r"missing-prompt\.md"):
        prompts.load_prompt("missing-prompt.md")


@given(st.dates())
def test_the_date_instruction_names_the_day_so_relative_dates_can_be_resolved(day: date) -> None:
    line = prompts.current_date_instruction(day)
    assert day.isoformat() in line
    assert f"{day:%A}" in line


def test_the_orchestrator_prompt_carries_the_questions_contract() -> None:
    prompt = prompts.load_prompt(ORCHESTRATOR_PROMPT).lower()
    for rule in (
        "never write questions in your reply",
        "never guess a missing detail",
        "when the user asks you to ask questions",
        "one call",
    ):
        assert rule in prompt
    # every occurrence of the tool name is the renamed one: the old name is gone, not aliased
    assert prompt.count("ask_user") == prompt.count("ask_user_questions")


def test_the_date_instruction_defaults_to_the_current_day() -> None:
    assert datetime.now().astimezone().date().isoformat() in prompts.todays_date_instruction()
