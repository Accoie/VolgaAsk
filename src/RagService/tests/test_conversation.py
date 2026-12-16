import asyncio
import json
from unittest.mock import Mock

from api import Question, answer, app
from processing.answer_service import AnswerService
from processing.generator import Generator
from processing.retriever import Passage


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
    search.passages.return_value = [
        Passage("Поступление", "first", 1, [], "Приём", "a"),
        Passage("Шкала баллов", "second", 7, [3], "РИТМ", "b"),
    ]
    monkeypatch.setattr(app.state, "answers", AnswerService(search, Generator(provider)), raising=False)

    request = Question(question="А если 85?", search_query="Оценка за 85 баллов по РИТМ")
    result = asyncio.run(events(request))

    search.passages.assert_called_once_with(request.search_query)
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
    monkeypatch.setattr(app.state, "answers", AnswerService(search, Generator(provider)), raising=False)
    result = asyncio.run(events(Question(question="Объясни проще", history=[dict(question="85?", answer="Оценка хорошо")], kind="explanation")))
    assert result[0]["text"] == "Это "
    assert result[-1]["sources"] == []
    search.passages.assert_not_called()


def test_source_request_uses_saved_pages_without_search(monkeypatch):
    search = Mock()
    monkeypatch.setattr(app.state, "answers", AnswerService(search, Mock()), raising=False)
    request = Question(question="Откуда?", kind="source_request",
                       history=[dict(question="85?", answer="Хорошо")],
                       sources=[dict(title="РИТМ", pages=[3, 5])])
    result = asyncio.run(events(request))
    assert "РИТМ" in result[0]["text"] and "3, 5" in result[0]["text"]
    search.passages.assert_not_called()
