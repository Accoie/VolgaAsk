import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from aio_pika import DeliveryMode
from pamqp.commands import Basic

from document_review.consumer import RESULT_QUEUE, ReviewCommandConsumer
from document_review.review_result_repository import RESULT_RETENTION, ReviewResultRepository
from document_review.schemas import ReviewCommand


@pytest.fixture
def result_repository(tmp_path):
    return ReviewResultRepository(tmp_path / "reviews.sqlite")


@pytest.fixture
def command():
    return {
        "message_id": str(uuid4()), "message_type": "review_document", "allow_external": True, "turn_id": 1,
        "chat_id": str(uuid4()), "file_id": str(uuid4()),
    }


@pytest.fixture
def message(command):
    delivery = Mock(body=json.dumps(command).encode(), ack=AsyncMock(), nack=AsyncMock(), reject=AsyncMock())
    delivery.channel.is_closed = False
    return delivery


@pytest.mark.asyncio
async def test_consumer_publishes_persistent_result_before_acknowledging_command(command, message, result_repository):
    # Arrange
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Результат проверки")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    calls = Mock()
    calls.attach_mock(exchange.publish, "publish")
    calls.attach_mock(message.ack, "ack")

    # Act
    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)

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
async def test_consumer_requeues_command_when_result_is_not_confirmed(message, monkeypatch, result_repository):
    # Arrange
    monkeypatch.setattr("document_review.consumer.RETRY_DELAY_SECONDS", 0)
    service = Mock(review_stored_document=AsyncMock(return_value=("failed", "Документ не найден.")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Nack()))

    # Act
    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)

    # Assert
    message.ack.assert_not_awaited()
    message.nack.assert_awaited_once_with(requeue=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [
    {"allow_external": "true"}, {"allow_external": 1}, {"allow_external": None},
    {"turn_id": 0}, {"file_id": "00000000-0000-0000-0000-000000000000"},
])
async def test_consumer_rejects_malformed_command_without_running_review(command, message, invalid, result_repository):
    message.body = json.dumps(command | invalid).encode()
    exchange = Mock(publish=AsyncMock())
    service = Mock(review_stored_document=AsyncMock())

    # Act
    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)

    # Assert
    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    message.nack.assert_not_awaited()
    exchange.publish.assert_not_awaited()
    service.review_stored_document.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("permission", [{}, {"allow_external": False}], ids=["legacy", "denied"])
async def test_only_explicit_permission_allows_external_review(command, message, permission, result_repository):
    command.pop("allow_external")
    command.update(permission)
    message.body = json.dumps(command).encode()
    service = Mock(review_stored_document=AsyncMock(return_value=("failed", "Нет согласия")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))

    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)

    assert service.review_stored_document.await_args.kwargs == {"allow_external": False}


@pytest.mark.asyncio
async def test_redelivery_after_restart_publishes_saved_report_only(message, result_repository, monkeypatch):
    monkeypatch.setattr("document_review.consumer.RETRY_DELAY_SECONDS", 0)
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Готово")))
    exchange = Mock(publish=AsyncMock(side_effect=[Basic.Nack(), Basic.Ack()]))

    monkeypatch.setattr("document_review.review_result_repository.time", lambda: 0)
    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)
    monkeypatch.setattr("document_review.review_result_repository.time", lambda: RESULT_RETENTION.total_seconds() + 1)
    await ReviewCommandConsumer(service, ReviewResultRepository(result_repository.path))._process_delivery(message, exchange)

    service.review_stored_document.assert_awaited_once()
    first, second = exchange.publish.await_args_list
    assert first.args[0].body == second.args[0].body
    message.ack.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"file_id": str(uuid4())}, {"chat_id": str(uuid4())}, {"turn_id": 2}, {"allow_external": False},
])
async def test_reused_request_id_cannot_publish_another_commands_result(command, message, result_repository, changes):
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Готово")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    consumer = ReviewCommandConsumer(service, result_repository)
    await consumer._process_delivery(message, exchange)

    message.body = json.dumps(command | changes).encode()
    await consumer._process_delivery(message, exchange)

    message.reject.assert_awaited_once_with(requeue=False)
    exchange.publish.assert_awaited_once()
    service.review_stored_document.assert_awaited_once()


@pytest.mark.asyncio
async def test_only_confirmed_reports_expire(command, message, result_repository, monkeypatch):
    service = Mock(review_stored_document=AsyncMock(return_value=("completed", "Готово")))
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    request = ReviewCommand.model_validate(command)
    monkeypatch.setattr("document_review.review_result_repository.time", lambda: 0)

    await ReviewCommandConsumer(service, result_repository)._process_delivery(message, exchange)

    assert result_repository.find_review_result(request).report == "Готово"
    monkeypatch.setattr("document_review.review_result_repository.time", lambda: RESULT_RETENTION.total_seconds() + 1)
    assert result_repository.find_review_result(request) is None
