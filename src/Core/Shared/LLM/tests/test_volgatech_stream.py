import json

import httpx
import pytest
from llm.exceptions import VolgatechError, VolgatechInvalidResponseError
from llm.volgatech import VolgatechProvider


@pytest.mark.parametrize("completion", ["data: [DONE]\n\n", ""])
def test_json_stream_requires_completion(monkeypatch, completion):
    # Arrange
    events = [
        {"choices": [{"delta": {"reasoning_content": "мысль"}}]},
        {"choices": [{"delta": {"content": '{"count":'}}]},
        {"choices": [{"delta": {"content": ' 3, "accepted": true}'}}]},
    ]
    content = "".join(f"data: {json.dumps(event)}\n\n" for event in events) + completion
    response = httpx.Response(200, text=content, headers={"content-type": "text/event-stream"})

    def check_request(request):
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["response_format"]["type"] == "json_schema"
        return response

    monkeypatch.setenv("VOLGATECH_API_KEY", "test-token")
    client = httpx.Client(transport=httpx.MockTransport(check_request))
    monkeypatch.setattr(httpx, "stream", client.stream)
    provider = VolgatechProvider(structured_output=True)

    # Act & Assert
    with client:
        if completion:
            result = provider.request_json("instruction", "message", {"type": "object"})
            assert result == {"count": 3, "accepted": True}
        else:
            with pytest.raises(VolgatechInvalidResponseError):
                provider.request_json("instruction", "message", {"type": "object"})


@pytest.mark.parametrize("as_stream", [True, False])
def test_valid_json_with_truncated_finish_is_not_a_completed_answer(monkeypatch, as_stream):
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-token")
    content = {"content": '{"count": 2}'}
    choice = {"finish_reason": "length", "message": content, "delta": content}
    event = {"choices": [choice]}
    response = httpx.Response(200, json=event)
    if as_stream:
        response = httpx.Response(200, text=f"data: {json.dumps(event)}\n\ndata: [DONE]\n\n")
    with httpx.Client(transport=httpx.MockTransport(lambda _: response)) as client:
        monkeypatch.setattr(httpx, "stream", client.stream)
        with pytest.raises(VolgatechInvalidResponseError):
            VolgatechProvider().request_json("instruction", "message", {})


@pytest.mark.parametrize(
    ("variable", "provider"),
    [
        ("VOLGATECH_DOCUMENT_MODEL", VolgatechProvider.for_documents),
        ("VOLGATECH_RECOGNITION_MODEL", VolgatechProvider.for_recognition),
    ],
)
def test_specialized_provider_uses_configured_model_or_common_model(monkeypatch, variable, provider):
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-token")
    monkeypatch.setenv("VOLGATECH_MODEL", "common")
    selected = []

    def respond(request):
        selected.append(json.loads(request.content)["model"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, "stream", client.stream)
        monkeypatch.delenv(variable, raising=False)
        provider().request_json("instruction", "message", {})
        monkeypatch.setenv(variable, "specialized")
        provider().request_json("instruction", "message", {})

    assert selected == ["common", "specialized"]


def test_anonymization_requests_structured_output_from_chat_model(monkeypatch):
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-token")
    monkeypatch.setenv("VOLGATECH_MODEL", "chat")
    monkeypatch.setenv("VOLGATECH_DOCUMENT_MODEL", "indexer")

    def respond(request):
        payload = json.loads(request.content)
        assert payload["model"] == "chat"
        assert payload["response_format"]["type"] == "json_schema"
        assert payload["response_format"]["json_schema"]["strict"] is True
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, "stream", client.stream)
        VolgatechProvider.for_anonymization().request_json("instruction", "message", {"type": "object"})


def test_missing_model_stops_request_before_transport(monkeypatch):
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-token")
    monkeypatch.delenv("VOLGATECH_MODEL")
    monkeypatch.setattr(httpx, "stream", lambda *args, **kwargs: pytest.fail("Запрос без модели"))

    with pytest.raises(VolgatechError, match="модель"):
        VolgatechProvider().request_json("instruction", "message", {})
