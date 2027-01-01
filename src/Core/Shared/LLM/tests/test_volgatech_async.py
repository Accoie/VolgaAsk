import json

import httpx
import pytest
from llm.exceptions import VolgatechInvalidResponseError, VolgatechTimeoutError
from llm.volgatech import VolgatechProvider


@pytest.mark.asyncio
async def test_async_volgatech_collects_sse_before_parsing_json(monkeypatch):
    # Arrange
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-key")
    client = httpx.AsyncClient

    async def respond(request):
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["response_format"]["json_schema"]["schema"] == {"type": "object"}
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            text=(
                'data: {"choices":[{"delta":{"content":"{\\"items\\":"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"[]}"}}]}\n\ndata: [DONE]\n\n'
            ),
        )

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **options: client(transport=httpx.MockTransport(respond), **options)
    )

    # Act
    result = await VolgatechProvider(structured_output=True).request_json_async(
        "Подбери замены", [], {"type": "object"}
    )

    # Assert
    assert result == {"items": []}


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout", [True, False])
async def test_async_volgatech_maps_timeout_and_incomplete_stream(monkeypatch, timeout):
    # Arrange
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-key")
    client = httpx.AsyncClient

    async def respond(request):
        if timeout:
            raise httpx.ReadTimeout("test timeout", request=request)
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text="data: {}\n\n")

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **options: client(transport=httpx.MockTransport(respond), **options)
    )

    # Act & Assert
    with pytest.raises(VolgatechTimeoutError if timeout else VolgatechInvalidResponseError):
        await VolgatechProvider().request_json_async("Подбери замены", [], {"type": "object"})


@pytest.mark.asyncio
@pytest.mark.parametrize("structured", [False, True])
async def test_interrupted_stream_cannot_finish_successfully(monkeypatch, structured):
    monkeypatch.setenv("VOLGATECH_API_KEY", "test-key")
    events = 'data: {"choices":[{"delta":{"content":"{}"},"finish_reason":"length"}]}\n\ndata: [DONE]\n\n'
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=events))
    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **options: client(transport=transport, **options))
    provider = VolgatechProvider()
    with pytest.raises(VolgatechInvalidResponseError):
        if structured:
            await provider.request_json_async("", [], {})
        else:
            async for _ in provider.stream([]):
                pass
