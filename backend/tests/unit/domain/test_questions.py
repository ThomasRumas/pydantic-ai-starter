from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.domain.errors import InvalidQuestionnaireError
from src.domain.questions import (
    DEFAULT_SUBMIT_LABEL,
    MAX_OPTIONS,
    MAX_QUESTIONS,
    MIN_OPTIONS,
    Question,
    build_questionnaire,
)

text = st.text(alphabet="abcdef ", max_size=5)
questions = st.builds(Question, text, st.lists(text, max_size=8).map(tuple))


@given(st.lists(questions, max_size=6))
def test_a_form_is_always_within_the_bounds_or_refused(drafts: list[Question]) -> None:
    try:
        form = build_questionnaire("Title", "intro", "Go", drafts)
    except InvalidQuestionnaireError:
        usable = [
            q
            for q in drafts
            if q.question.strip()
            and len({o.strip() for o in q.options if o.strip()}) >= MIN_OPTIONS
        ]
        assert not usable
        return
    assert 1 <= len(form.questions) <= MAX_QUESTIONS
    for question in form.questions:
        assert question.question == question.question.strip() != ""
        assert MIN_OPTIONS <= len(question.options) <= MAX_OPTIONS
        assert len(set(question.options)) == len(question.options)
        assert all(option == option.strip() != "" for option in question.options)


def test_a_draft_over_the_bounds_is_cut_instead_of_rejected() -> None:
    drafts = [Question(f"q{i}", ("a", "b", "c", "d", "e", "a")) for i in range(5)]
    form = build_questionnaire("T", "", "Go", drafts)
    assert [q.question for q in form.questions] == ["q0", "q1", "q2"]
    assert all(q.options == ("a", "b", "c", "d") for q in form.questions)


def test_a_question_without_a_real_choice_is_dropped() -> None:
    drafts = [
        Question("one option", ("a", "a")),
        Question("ok", ("a", "b")),
        Question(" ", ("a", "b")),
    ]
    assert [q.question for q in build_questionnaire("T", "", "Go", drafts).questions] == ["ok"]


def test_the_order_of_the_questions_and_options_is_kept() -> None:
    form = build_questionnaire("T", "", "Go", [Question("q", ("z", "y", "x"))])
    assert form.questions[0].options == ("z", "y", "x")


def test_the_texts_are_trimmed_and_the_button_has_a_default_label() -> None:
    form = build_questionnaire("  Title ", " why ", "  ", [Question(" q ", (" a ", "b"))])
    assert (form.title, form.intro, form.submit_label) == ("Title", "why", DEFAULT_SUBMIT_LABEL)
    assert form.questions[0] == Question("q", ("a", "b"))


@pytest.mark.parametrize("title", ["", "   "])
def test_a_form_needs_a_title(title: str) -> None:
    with pytest.raises(InvalidQuestionnaireError, match="title"):
        build_questionnaire(title, "", "Go", [Question("q", ("a", "b"))])


def test_a_form_needs_a_usable_question() -> None:
    with pytest.raises(InvalidQuestionnaireError, match="at least one question"):
        build_questionnaire("T", "", "Go", [])
