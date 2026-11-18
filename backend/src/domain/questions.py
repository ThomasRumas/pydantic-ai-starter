"""Questions the orchestrator may put to the user, one bounded batch at a time."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from src.domain.errors import InvalidQuestionnaireError

MAX_QUESTIONS = 3
MIN_OPTIONS = 2
MAX_OPTIONS = 4
MAX_QUESTION_ROUNDS = 2  # consecutive batches before the orchestrator has to act
DEFAULT_SUBMIT_LABEL = "Submit"


@dataclass(frozen=True, slots=True)
class Question:
    question: str
    options: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Questionnaire:
    """A form of single-choice questions, as the user will see it."""

    title: str
    intro: str
    submit_label: str
    questions: tuple[Question, ...]


def build_questionnaire(
    title: str, intro: str, submit_label: str, drafts: Sequence[Question]
) -> Questionnaire:
    """Bring a model's draft within the bounds instead of rejecting it.

    A small model often writes 4 questions or 5 options: the first MAX_QUESTIONS questions are kept,
    each with at most MAX_OPTIONS distinct options. A question left with fewer than MIN_OPTIONS
    options is not a choice and is dropped. Raises when nothing usable is left.
    """
    questions: list[Question] = []
    for draft in drafts:
        text = draft.question.strip()
        options = tuple(dict.fromkeys(o.strip() for o in draft.options if o.strip()))[:MAX_OPTIONS]
        if text and len(options) >= MIN_OPTIONS:
            questions.append(Question(text, options))
    if not questions:
        raise InvalidQuestionnaireError(
            f"a form needs at least one question with {MIN_OPTIONS} to {MAX_OPTIONS} options"
        )
    if not title.strip():
        raise InvalidQuestionnaireError("a form needs a title")
    return Questionnaire(
        title.strip(),
        intro.strip(),
        submit_label.strip() or DEFAULT_SUBMIT_LABEL,
        tuple(questions[:MAX_QUESTIONS]),
    )
