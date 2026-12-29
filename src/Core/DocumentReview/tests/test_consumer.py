import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from aio_pika import DeliveryMode
from document_review.consumer import RESULT_QUEUE, ReviewCommandConsumer
from pamqp.commands import Basic


@pytest.fixture
def command():
    return {
        "message_id": str(uuid4()),
        "message_type": "review_document",
        "allow_external": True,
        "turn_id": 1,
        "chat_id": str(uuid4()),
        "file_id": str(uuid4()),
    }


@pytest.fixture
def message(command):
    delivery = Mock(body=json.dumps(command).encode(), ack=AsyncMock(), nack=AsyncMock(), reject=AsyncMock())
    delivery.channel.is_closed = False
    return delivery


@pytest.mark.asyncio
async def test_consumer_publishes_persistent_result_before_acknowledging_command(command, message):
    # Arrange
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Результат проверки")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    calls = Mock()
    calls.attach_mock(exchange.publish, "publish")
    calls.attach_mock(message.ack, "ack")

    # Act
    await ReviewCommandConsumer(service)._process_delivery(message, exchange)

    # Assert
    published = exchange.publish.call_args
    result = json.loads(published.args[0].body)
    assert [event[0] for event in calls.mock_calls] == ["publish", "ack"]
    assert published.kwargs["routing_key"] == RESULT_QUEUE
    assert published.kwargs["mandatory"]
    assert published.args[0].delivery_mode == DeliveryMode.PERSISTENT
    assert result["request_id"] == command["message_id"]
    assert result["turn_id"] == command["turn_id"]
    assert result["chat_id"] == command["chat_id"]
    assert result["file_id"] == command["file_id"]
    assert result["status"] == "completed"
    assert result["report"] == "Результат проверки"
    assert service.review_stored_document.await_args.kwargs == {"allow_external": True}


@pytest.mark.asyncio
async def test_consumer_requeues_command_when_result_is_not_confirmed(message, monkeypatch):
    # Arrange
    monkeypatch.setattr("document_review.consumer.RETRY_DELAY_SECONDS", 0)
    service = Mock(review_stored_document=AsyncMock(return_value=("failed", "Документ не найден.")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Nack()))

    # Act
    await ReviewCommandConsumer(service)._process_delivery(message, exchange)

    # Assert
    message.ack.assert_not_awaited()
    message.nack.assert_awaited_once_with(requeue=True)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid",
    [
        {"allow_external": "true"},
        {"allow_external": 1},
        {"allow_external": None},
        {"turn_id": 0},
        {"file_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
async def test_consumer_rejects_malformed_command_without_running_review(command, message, invalid):
    message.body = json.dumps(command | invalid).encode()
    exchange = Mock(publish=AsyncMock())
    service = Mock(review_stored_document=AsyncMock())

    # Act
    await ReviewCommandConsumer(service)._process_delivery(message, exchange)

    # Assert
    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    message.nack.assert_not_awaited()
    exchange.publish.assert_not_awaited()
    service.review_stored_document.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("permission", [{}, {"allow_external": False}], ids=["legacy", "denied"])
async def test_only_explicit_permission_allows_external_review(command, message, permission):
    command.pop("allow_external")
    command.update(permission)
    message.body = json.dumps(command).encode()
    service = Mock(review_stored_document=AsyncMock(return_value=("failed", "Нет согласия")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))

    await ReviewCommandConsumer(service)._process_delivery(message, exchange)

    assert service.review_stored_document.await_args.kwargs == {"allow_external": False}


@pytest.mark.asyncio
async def test_redelivery_after_publish_timeout_preserves_message_identity(message, monkeypatch):
    monkeypatch.setattr("document_review.consumer.RETRY_DELAY_SECONDS", 0)
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Готово")))
    exchange = Mock(publish=AsyncMock(side_effect=[TimeoutError(), Basic.Ack()]))
    consumer = ReviewCommandConsumer(service)

    await consumer._process_delivery(message, exchange)
    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_awaited()

    await consumer._process_delivery(message, exchange)
    first, second = exchange.publish.await_args_list
    assert first.args[0].message_id == second.args[0].message_id
    assert first.args[0].correlation_id == second.args[0].correlation_id
    message.ack.assert_awaited_once()
