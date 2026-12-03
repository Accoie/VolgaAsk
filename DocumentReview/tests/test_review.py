import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
from docx import Document

from document_review import DocumentReviewService
from llm.gigachat import GigaChatError, GigaChatProvider
from document_review.prompts import ANONYMIZATION_PROMPT, REVIEW_PROMPT, REVIEW_REQUEST
from document_review.schemas import AnonymizationError, ReviewError


@pytest.fixture
def source():
    """Создаёт исходный DOCX с вымышленным именем."""
    doc = Document()
    doc.add_paragraph("Заявитель: Петров Пётр")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "source.docx"
        doc.save(str(path))
        yield path


def local_model(instruction, data, schema):
    if instruction == ANONYMIZATION_PROMPT:
        return {"items": [{"paragraph_index": 0, "original": "Петров Пётр", "replacement": "Соколов Антон"}]}
    return {"verdict": "safe"}


def assert_fake_applicant(text):
    """Проверяет сохранение поля и замену имени."""
    label, name = text.split(": ")
    assert label == "Заявитель"
    assert len(name.split()) == 2
    assert not {"Петров", "Пётр"}.intersection(name.split())


def test_external_review(source, monkeypatch):
    """Проверяет отправку обезличенного текста и получение отчёта."""
    paths = []
    report = "Приложите квитанцию для подтверждения суммы."

    def respond(request):
        paths.append(request.url.path)
        if request.url.path.endswith("/oauth"):
            assert request.headers["Authorization"] == "Basic test-key"
            return httpx.Response(200, json={"access_token": "test-token"})
        assert request.headers["Authorization"] == "Bearer test-token"
        payload = json.loads(request.content)
        system, user = payload["messages"]
        assert system["content"] == REVIEW_PROMPT
        document = user["content"].splitlines()[-1]
        assert_fake_applicant(document)
        assert user["content"] == REVIEW_REQUEST.format(text=document)
        choice = {"finish_reason": "stop", "message": {"content": report}}
        return httpx.Response(200, json={"choices": [choice]})

    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-key")
    service = DocumentReviewService(GigaChatProvider(
        REVIEW_PROMPT, httpx.MockTransport(respond)))
    monkeypatch.setattr(service.model, "request_json", local_model)
    assert service.review(source, allow_external=True) == report
    assert paths == ["/api/v2/oauth", "/v1/chat/completions"]


@pytest.mark.parametrize("verdict", ["leak", "content_changed", "uncertain"])
def test_external_guard(source, monkeypatch, verdict):
    """Блокирует отправку без разрешения или положительной проверки."""
    service = DocumentReviewService()
    monkeypatch.setattr(service.gateway, "review", lambda *_: pytest.fail("Вызван внешний шлюз"))
    monkeypatch.setattr(service.model, "request_json", local_model)
    assert service.check(source).safe
    with pytest.raises(ReviewError, match="разрешение"):
        service.review(source)

    def reject(*args):
        response = local_model(*args)
        return {"verdict": verdict} if "verdict" in response else response

    monkeypatch.setattr(service.model, "request_json", reject)
    with pytest.raises(ReviewError, match="заблокирована"):
        service.review(source, allow_external=True)


@pytest.mark.parametrize("invalid", ["verdict: safe", "", "Ошибка"])
def test_unknown_verdict_blocks_review(source, monkeypatch, invalid):
    service = DocumentReviewService()
    monkeypatch.setattr(service.gateway, "review", lambda *_: pytest.fail("Вызван внешний шлюз"))
    monkeypatch.setattr(service.model, "request_json", lambda prompt, data, schema:
                        local_model(prompt, data, schema) if prompt == ANONYMIZATION_PROMPT else {"verdict": invalid})
    with pytest.raises(ReviewError, match="заблокирована"):
        service.review(source, allow_external=True)


@pytest.mark.parametrize("reason", ["length", "blacklist"])
def test_completion_stop_reason(reason):
    """Проверяет повтор по лимиту и остановку при ограничении."""
    limits = []

    def respond(request):
        payload = json.loads(request.content)
        limits.append(payload["max_tokens"])
        assert payload["messages"][0]["content"] == "Заявление"
        status = reason if len(limits) == 1 else "stop"
        return httpx.Response(200, json={"choices": [{"finish_reason": status, "message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        payload = {"messages": [{"role": "user", "content": "Заявление"}]}
        if reason == "length":
            assert GigaChatProvider._complete(client, payload) == "{}"
            assert limits == [4096, 8192]
        else:
            with pytest.raises(GigaChatError, match="blacklist"):
                GigaChatProvider._complete(client, payload)
            assert limits == [4096]


@pytest.mark.parametrize("failure", ["timeout", "unavailable", "invalid"])
def test_failed_analysis(monkeypatch, failure):
    """Проверяет ошибки внешнего анализа."""
    paths = []

    def respond(request):
        path = request.url.path
        paths.append(path)
        if path.endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "test-token"})
        if path.endswith("/completions"):
            if failure == "timeout":
                raise httpx.ReadTimeout("timeout", request=request)
            if failure == "unavailable":
                return httpx.Response(503)
            choice = {"finish_reason": "stop", "message": {"content": " "}}
            return httpx.Response(200, json={"choices": [choice]})
        return httpx.Response(200)

    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-key")
    provider = GigaChatProvider(REVIEW_PROMPT, httpx.MockTransport(respond))
    with pytest.raises(GigaChatError):
        provider.review("Заявление")
    assert paths == ["/api/v2/oauth", "/v1/chat/completions"]
