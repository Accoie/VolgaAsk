"""Контракт истории для классификации и генерации ответа."""
from dataclasses import dataclass
from enum import StrEnum


class QuestionKind(StrEnum):
    NEW = "new_question"
    FOLLOW_UP = "follow_up"
    SOURCE = "source_request"
    EXPLANATION = "explanation"
    VERIFICATION = "verification"
    SMALL_TALK = "small_talk"
    OUT_OF_SCOPE = "out_of_scope"


@dataclass(frozen=True)
class HistoryEntry:
    """Одна завершённая пара реплик."""

    question: str
    answer: str
    kind: QuestionKind = QuestionKind.NEW
    id: int | None = None
    parentTurnId: int | None = None
