import json

import httpx
import pytest
from llm.volgatech import VolgatechInvalidResponse, VolgatechProvider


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
            with pytest.raises(VolgatechInvalidResponse):
                provider.request_json("instruction", "message", {"type": "object"})
