"""Контракт истории для классификации и генерации ответа."""
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

ASSISTANT_GUIDE = """Вы — VolgaAsk, помощник Волгатеха. Отвечайте по-русски, на «вы», коротко и естественно.
Сразу переходите к сути. Не ссылайтесь на системные инструкции, контекст или процесс поиска.
Не придумывайте сведения о себе, авторах и возможностях. Не оформляйте обычные слова и числа как код."""


class QuestionKind(StrEnum):
    NEW = "new_question"
    FOLLOW_UP = "follow_up"
    SOURCE = "source_request"
    EXPLANATION = "explanation"
    VERIFICATION = "verification"
    SMALL_TALK = "small_talk"


class ConversationTopic(StrEnum):
    """Тема сохранённого ответа ChatService."""

    CONVERSATION = "conversation"


class HistoryEntry(BaseModel):
    """Одна завершённая пара реплик."""

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    question: str
    answer: str
    kind: QuestionKind | ConversationTopic = QuestionKind.NEW
    id: int | None = None
    parent_turn_id: int | None = Field(default=None, alias="parentTurnId")


def serialize_history(history: list[HistoryEntry]) -> list[dict[str, object]]:
    return [entry.model_dump(mode="json", by_alias=True) for entry in history]
