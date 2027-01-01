import asyncio
import json
from unittest.mock import Mock

import pytest
from api import Question, answer, app
from llm.conversation import ConversationTopic, HistoryEntry, QuestionKind
from llm.exceptions import VolgatechError
from processing.answer_service import AnswerService, Source
from processing.generator import AnswerGenerator
from processing.retriever import DocumentFragment


@pytest.fixture
def search():
    return Mock()


@pytest.fixture
def provider(monkeypatch, search):
    model = Mock()
    service = AnswerService(search, AnswerGenerator(model))
    monkeypatch.setattr(app.state, "answers", service, raising=False)
    return model


async def read_events(request: Question) -> list[dict]:
    """Читает внутренний поток RAG как потребитель API."""
    return [json.loads(line.removeprefix("data: ")) async for line in answer(request)]


def test_search_uses_rewrite_but_answer_keeps_question_and_only_valid_references(search, provider):
    async def stream(messages):
        assert messages[-1]["content"].endswith("А если 85?")
        yield "Хорошо. [[2"
        yield "]] [[2]] [[99]]"

    provider.stream = stream
    search.retrieve_document_fragments.return_value = [
        DocumentFragment("Поступление", "first", 1, [], "Приём", "a"),
        DocumentFragment("Шкала баллов", "second", 7, [3], "РИТМ", "b"),
    ]

    request = Question(
        question="А если 85?",
        search_query="Оценка за 85 баллов по РИТМ",
        kind=QuestionKind.FOLLOW_UP,
        history=[HistoryEntry(question="Шкала РИТМ?", answer="От 90 отлично")],
    )
    result = asyncio.run(read_events(request))

    search.retrieve_document_fragments.assert_called_once_with(request.search_query)
    assert "".join(event["text"] for event in result).strip() == "Хорошо."
    assert result[-1]["sources"] == [
        {"documentId": "second", "chunkId": 7, "pages": [3], "title": "РИТМ", "version": "b"}
    ]


def test_explanation_uses_previous_answer_without_retrieval(search, provider):
    async def stream(messages):
        assert messages[-2] == {"role": "assistant", "content": "Оценка хорошо"}
        assert "Оценка хорошо" not in messages[-1]["content"]
        yield "Это четвёрка."

    provider.stream = stream
    request = Question(
        question="Объясни проще",
        history=[HistoryEntry(question="85?", answer="Оценка хорошо")],
        kind=QuestionKind.EXPLANATION,
    )
    result = asyncio.run(read_events(request))
    assert "".join(event["text"] for event in result) == "Это четвёрка."
    assert result[-1]["sources"] == []
    search.retrieve_document_fragments.assert_not_called()


def test_source_request_uses_saved_pages_without_search(search, provider):
    request = Question(
        question="Откуда?",
        kind=QuestionKind.SOURCE,
        history=[HistoryEntry(question="85?", answer="Хорошо")],
        sources=[Source(title="РИТМ", pages=[3, 5])],
    )
    result = asyncio.run(read_events(request))
    assert "РИТМ" in result[0]["text"] and "3, 5" in result[0]["text"]
    search.retrieve_document_fragments.assert_not_called()


@pytest.mark.parametrize("kind", [QuestionKind.SMALL_TALK, *ConversationTopic])
def test_non_document_dialogue_is_rejected_before_search(kind):
    with pytest.raises(ValueError):
        Question(question="Привет", kind=kind)


@pytest.mark.parametrize("kind", ["source_request", "explanation", "verification", "follow_up"])
def test_missing_context_cannot_create_unrelated_sources(search, provider, kind):
    async def stream(messages):
        yield "Уточните вопрос [[1]]"

    provider.stream = stream

    result = asyncio.run(read_events(Question(question="Откуда это?", kind=kind)))

    assert result[-1] == {"type": "done", "text": "", "sources": []}
    assert "".join(event["text"] for event in result).strip() == "Уточните вопрос"
    search.retrieve_document_fragments.assert_not_called()


@pytest.mark.parametrize("error_type", [RuntimeError, VolgatechError])
def test_interrupted_generation_ends_with_error_without_confirming_sources(search, provider, error_type):
    async def stream(messages):
        yield "Частичный ответ [[1]] "
        raise error_type("internal provider details")

    search.retrieve_document_fragments.return_value = [DocumentFragment("Правила", "first", 1, [5], "Устав", "v1")]
    provider.stream = stream

    result = asyncio.run(read_events(Question(question="Что сказано в уставе?")))

    assert result[-1]["type"] == "error"
    assert "internal provider details" not in result[-1]["text"]
    assert all(event["type"] != "done" for event in result)
    assert "Частичный ответ" in "".join(event["text"] for event in result[:-1])


@pytest.mark.parametrize("kind", ["follow_up", "verification", "explanation"])
def test_missing_history_requests_clarification_without_retrieval(search, provider, kind):
    async def stream(messages):
        assert "предыдущего ответа нет" in messages[0]["content"]
        yield "Что именно нужно уточнить?"

    provider.stream = stream

    result = asyncio.run(read_events(Question(question="А почему?", kind=kind)))

    search.retrieve_document_fragments.assert_not_called()
    assert result[-1]["sources"] == []
