import asyncio
import json
from unittest.mock import Mock

import pytest

from api import Question, answer, app
from processing.answer_service import AnswerService
from processing.generator import AnswerGenerator
from processing.retriever import DocumentFragment


async def events(request):
    """Читает внутренний поток RAG как потребитель API."""
    return [json.loads(line.removeprefix("data: ")) async for line in answer(request)]


def test_search_uses_rewrite_but_answer_keeps_question_and_only_valid_references(monkeypatch):
    provider = Mock()

    async def stream(messages):
        assert messages[-1]["content"].endswith("А если 85?")
        yield "Хорошо. [[2"
        yield "]] [[2]] [[99]]"

    provider.stream = stream
    search = Mock()
    search.retrieve_document_fragments.return_value = [
        DocumentFragment("Поступление", "first", 1, [], "Приём", "a"),
        DocumentFragment("Шкала баллов", "second", 7, [3], "РИТМ", "b"),
    ]
    monkeypatch.setattr(app.state, "answers", AnswerService(search, AnswerGenerator(provider)), raising=False)

    request = Question(question="А если 85?", search_query="Оценка за 85 баллов по РИТМ",
                       kind="follow_up", history=[dict(question="Шкала РИТМ?", answer="От 90 отлично")])
    result = asyncio.run(events(request))

    search.retrieve_document_fragments.assert_called_once_with(request.search_query)
    assert "".join(event["text"] for event in result).strip() == "Хорошо."
    assert result[-1]["sources"] == [
        {"documentId": "second", "chunkId": 7, "pages": [3], "title": "РИТМ", "version": "b"}
    ]


def test_explanation_uses_previous_answer_without_retrieval(monkeypatch):
    provider = Mock()

    async def stream(messages):
        assert "Оценка хорошо" in messages[-1]["content"]
        yield "Это четвёрка."

    provider.stream = stream
    search = Mock()
    monkeypatch.setattr(app.state, "answers", AnswerService(search, AnswerGenerator(provider)), raising=False)
    result = asyncio.run(events(Question(question="Объясни проще", history=[dict(question="85?", answer="Оценка хорошо")], kind="explanation")))
    assert "".join(event["text"] for event in result) == "Это четвёрка."
    assert result[-1]["sources"] == []
    search.retrieve_document_fragments.assert_not_called()


def test_source_request_uses_saved_pages_without_search(monkeypatch):
    search = Mock()
    monkeypatch.setattr(app.state, "answers", AnswerService(search, Mock()), raising=False)
    request = Question(question="Откуда?", kind="source_request",
                       history=[dict(question="85?", answer="Хорошо")],
                       sources=[dict(title="РИТМ", pages=[3, 5])])
    result = asyncio.run(events(request))
    assert "РИТМ" in result[0]["text"] and "3, 5" in result[0]["text"]
    search.retrieve_document_fragments.assert_not_called()


def test_greeting_uses_model_without_retrieval(monkeypatch):
    provider = Mock()

    async def stream(messages):
        yield "Добрый день!"

    provider.stream = stream
    search = Mock()
    monkeypatch.setattr(app.state, "answers", AnswerService(search, AnswerGenerator(provider)), raising=False)
    result = asyncio.run(events(Question(question="Привет", kind="small_talk")))

    assert "".join(event["text"] for event in result) == "Добрый день!"
    search.retrieve_document_fragments.assert_not_called()


@pytest.mark.parametrize("kind", ["source_request", "explanation", "verification", "follow_up", "out_of_scope"])
def test_missing_context_cannot_create_unrelated_sources(monkeypatch, kind):
    async def stream(messages):
        yield "Уточните вопрос [[1]]"

    search = Mock()
    service = AnswerService(search, AnswerGenerator(Mock(stream=stream)))
    monkeypatch.setattr(app.state, "answers", service, raising=False)

    result = asyncio.run(events(Question(question="Откуда это?", kind=kind)))

    assert result[-1] == {"type": "done", "text": "", "sources": []}
    assert "".join(event["text"] for event in result).strip() == "Уточните вопрос"
    search.retrieve_document_fragments.assert_not_called()


def test_interrupted_generation_ends_with_error_without_confirming_sources(monkeypatch):
    async def stream(messages):
        yield "Частичный ответ [[1]] "
        raise RuntimeError("internal provider details")

    search = Mock()
    search.retrieve_document_fragments.return_value = [DocumentFragment("Правила", "first", 1, [5], "Устав", "v1")]
    service = AnswerService(search, AnswerGenerator(Mock(stream=stream)))
    monkeypatch.setattr(app.state, "answers", service, raising=False)

    result = asyncio.run(events(Question(question="Что сказано в уставе?")))

    assert result[-1]["type"] == "error"
    assert "internal provider details" not in result[-1]["text"]
    assert all(event["type"] != "done" for event in result)
    assert "Частичный ответ" in "".join(event["text"] for event in result[:-1])


@pytest.mark.parametrize("kind", ["follow_up", "verification", "explanation"])
def test_missing_history_requests_clarification_without_retrieval(monkeypatch, kind):
    provider = Mock()
    search = Mock()

    async def stream(messages):
        assert "предыдущего ответа нет" in messages[0]["content"]
        yield "Что именно нужно уточнить?"

    provider.stream = stream
    monkeypatch.setattr(app.state, "answers", AnswerService(search, AnswerGenerator(provider)), raising=False)

    result = asyncio.run(events(Question(question="А почему?", kind=kind)))

    search.retrieve_document_fragments.assert_not_called()
    assert result[-1]["sources"] == []
