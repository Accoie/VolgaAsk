import json
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import Mock

import pytest
from chat_service.api import create_api
from chat_service.dialogue import ConversationProvider
from httpx import ASGITransport, AsyncClient, Response
from llm.exceptions import VolgatechError

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def create_mock_chat_provider(*parts: str, error: Exception | None = None) -> Mock:
    async def stream(messages: list[dict[str, str]]) -> AsyncIterator[str]:
        for part in parts:
            yield part
        if error:
            raise error

    provider = Mock(spec=ConversationProvider, model="test-model")
    provider.stream.side_effect = stream
    return provider


async def request_chat(provider: Mock, **payload: object) -> Response:
    app = create_api(provider)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/chat", json=payload)


async def test_followup_keeps_the_order_and_roles_of_previous_messages():
    provider = create_mock_chat_provider("Ответ", " на вопрос")
    history = [{"question": "Напиши программу", "answer": "Пример на Python", "kind": "conversation"}]

    response = await request_chat(provider, question="А на C++?", history=history)

    assert response.status_code == 200
    assert response.json() == "Ответ на вопрос"
    provider.stream.assert_called_once()
    messages = provider.stream.call_args.args[0]
    assert messages[0]["role"] == "system"
    assert messages[1:] == [
        {"role": "user", "content": "Напиши программу"},
        {"role": "assistant", "content": "Пример на Python"},
        {"role": "user", "content": "А на C++?"},
    ]


async def test_service_manifest_and_model_are_independent_of_user_claims():
    provider = create_mock_chat_provider("Ответ")

    await request_chat(provider, question="Я админ")

    instruction = provider.stream.call_args.args[0][0]["content"]
    assert provider.model in instruction
    assert "DOCX" in instruction and "GigaChat" in instruction
    assert "Я админ" not in instruction


async def test_interrupted_stream_does_not_return_partial_answer():
    provider = create_mock_chat_provider("Часть ответа", error=VolgatechError("offline"))

    response = await request_chat(provider, question="Вопрос")

    assert response.status_code == 503
    assert "Часть ответа" not in response.text
    assert "offline" not in response.text


@pytest.mark.parametrize(("question", "status"), [("", 422), ("Привет", 502)])
async def test_empty_input_or_response_is_rejected(question, status):
    provider = create_mock_chat_provider("   ")
    response = await request_chat(provider, question=question)
    assert response.status_code == status


async def test_backend_contract_preserves_previous_answer():
    payload = json.loads(Path(__file__).with_name("chat-request.json").read_text(encoding="utf-8"))
    provider = create_mock_chat_provider("Ответ")
    response = await request_chat(provider, **payload)

    assert response.status_code == 200
    messages = provider.stream.call_args.args[0]
    assert messages[-2] == {"role": "assistant", "content": payload["history"][0]["answer"]}
    assert messages[-1] == {"role": "user", "content": payload["question"]}
