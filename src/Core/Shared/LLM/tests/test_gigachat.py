import json
from unittest.mock import Mock

import httpx
import pytest
from llm.exceptions import GigaChatError
from llm.gigachat import GigaChatProvider


@pytest.fixture
def handler(monkeypatch):
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-key")
    monkeypatch.setenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
    monkeypatch.setenv("GIGACHAT_MODEL", "GigaChat")
    return Mock()


@pytest.mark.asyncio
async def test_async_gigachat_authorizes_and_retries_truncated_response(handler):
    # Arrange
    handler.side_effect = [
        httpx.Response(200, json={"access_token": "test-token"}),
        httpx.Response(200, json={"choices": [{"finish_reason": "length"}]}),
        httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": " Отчёт. "}}]}),
    ]
    provider = GigaChatProvider("Проверь документ", async_transport=httpx.MockTransport(handler))

    # Act
    report = await provider.generate_async("Обезличенный текст")

    # Assert
    assert report == "Отчёт."
    authorization, first, retry = [call.args[0] for call in handler.call_args_list]
    assert authorization.headers["Authorization"] == "Basic test-key"
    assert first.headers["Authorization"] == retry.headers["Authorization"] == "Bearer test-token"
    assert [json.loads(request.content)["max_tokens"] for request in (first, retry)] == [4096, 8192]
    assert json.loads(retry.content)["messages"][-1]["content"] == "Обезличенный текст"


def test_gigachat_authorizes_sends_text_and_returns_report(handler):
    # Arrange
    handler.side_effect = [
        httpx.Response(200, json={"access_token": "test-token"}),
        httpx.Response(
            200,
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": " Добавьте пояснение. "}},
                ]
            },
        ),
    ]
    provider = GigaChatProvider("Проверь документ", httpx.MockTransport(handler))

    # Act
    report = provider.generate("Заявление")

    # Assert
    assert report == "Добавьте пояснение."
    auth, completion = [call.args[0] for call in handler.call_args_list]
    assert auth.url.path == "/api/v2/oauth"
    assert auth.headers["Authorization"] == "Basic test-key"
    assert auth.content == b"scope=GIGACHAT_API_PERS"
    assert completion.url.path == "/v1/chat/completions"
    assert completion.headers["Authorization"] == "Bearer test-token"
    assert json.loads(completion.content)["messages"] == [
        {"role": "system", "content": "Проверь документ"},
        {"role": "user", "content": "Заявление"},
    ]


def test_gigachat_retries_truncated_response_with_larger_limit(handler):
    # Arrange
    handler.side_effect = [
        httpx.Response(200, json={"access_token": "test-token"}),
        httpx.Response(200, json={"choices": [{"finish_reason": "length"}]}),
        httpx.Response(
            200,
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": "Отчёт"}},
                ]
            },
        ),
    ]
    provider = GigaChatProvider("Проверь документ", httpx.MockTransport(handler))

    # Act
    report = provider.generate("Заявление")

    # Assert
    assert report == "Отчёт"
    completions = [json.loads(call.args[0].content) for call in handler.call_args_list[1:]]
    assert [payload["max_tokens"] for payload in completions] == [4096, 8192]
    assert all(payload["messages"][-1]["content"] == "Заявление" for payload in completions)


def test_gigachat_does_not_retry_blacklist(handler):
    # Arrange
    handler.side_effect = [
        httpx.Response(200, json={"access_token": "test-token"}),
        httpx.Response(200, json={"choices": [{"finish_reason": "blacklist"}]}),
    ]
    provider = GigaChatProvider("Проверь документ", httpx.MockTransport(handler))

    # Act & Assert
    with pytest.raises(GigaChatError, match="blacklist"):
        provider.generate("Заявление")

    # Assert
    assert handler.call_count == 2
    assert json.loads(handler.call_args.args[0].content)["max_tokens"] == 4096


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.ReadTimeout("timeout"), "Истекло время"),
        (httpx.Response(503), "HTTP 503"),
        (
            httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": " "}},
                    ]
                },
            ),
            "пустой текст",
        ),
    ],
    ids=["timeout", "service-unavailable", "blank-content"],
)
def test_gigachat_reports_failed_analysis(handler, failure, message):
    # Arrange
    handler.side_effect = [httpx.Response(200, json={"access_token": "test-token"}), failure]
    provider = GigaChatProvider("Проверь документ", httpx.MockTransport(handler))

    # Act & Assert
    with pytest.raises(GigaChatError, match=message):
        provider.generate("Заявление")

    # Assert
    assert [call.args[0].url.path for call in handler.call_args_list] == [
        "/api/v2/oauth",
        "/v1/chat/completions",
    ]
