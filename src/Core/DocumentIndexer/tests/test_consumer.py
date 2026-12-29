import asyncio
import json
from threading import Event
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest
from consumer import FAILED_QUEUE, MAX_ATTEMPTS, QUEUE, IndexingCommand, IndexingCommandConsumer
from indexer import DocumentIndexer
from pamqp.commands import Basic
from pipeline import DocumentError, DocumentProcessingError


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid",
    [
        {"message_type": "unknown"},
        {"message_id": "bad"},
        {"document_id": "bad"},
        {"file_path": "../outside.pdf"},
        {"file_path": ""},
    ],
)
async def test_invalid_command_is_quarantined_without_indexing(invalid):
    document_id = uuid4()
    command = {
        "message_type": "index_document",
        "message_id": str(uuid4()),
        "document_id": str(document_id),
        "file_path": f"raw/{document_id}.pdf",
    }
    message = Mock(body=json.dumps(command | invalid).encode(), reject=AsyncMock(), ack=AsyncMock(), nack=AsyncMock())
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    indexer = Mock(spec=DocumentIndexer)

    await IndexingCommandConsumer(indexer)._process_delivery(message, exchange)

    assert exchange.publish.await_args.kwargs["routing_key"] == FAILED_QUEUE
    assert exchange.publish.await_args.args[0].body == message.body
    message.ack.assert_awaited_once_with()
    message.nack.assert_not_awaited()
    indexer.index_document.assert_not_called()
    indexer.delete_document.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("message_type", ["index_document", "delete_document"])
async def test_consumer_routes_valid_command_and_acks_delivery(message_type):
    # Arrange
    document_id = uuid4()
    file_path = f"raw/{document_id}.pdf"
    command = IndexingCommand(
        message_id=uuid4(),
        message_type=message_type,
        document_id=document_id,
        file_path=file_path,
    )
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    indexer = Mock(spec=DocumentIndexer)
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock())
    expected_calls = {
        "index_document": call.index_document(document_id, file_path),
        "delete_document": call.delete_document(document_id),
    }

    # Act
    await IndexingCommandConsumer(indexer)._process_delivery(message, exchange)

    # Assert
    assert indexer.method_calls == [expected_calls[message_type]]
    message.ack.assert_awaited_once_with()


def indexing_delivery(attempt=1):
    document_id = uuid4()
    command = IndexingCommand(
        message_id=uuid4(),
        message_type="index_document",
        document_id=document_id,
        file_path=f"raw/{document_id}.pdf",
        attempt=attempt,
    )
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock(), nack=AsyncMock())
    message.channel.is_closed = False
    return command, message


@pytest.mark.asyncio
async def test_temporary_outage_retries_with_same_identity_and_increased_attempt(monkeypatch):
    monkeypatch.setattr("consumer.RETRY_DELAY_SECONDS", 0)
    command, message = indexing_delivery()
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    indexer = Mock(spec=DocumentIndexer)
    indexer.index_document.side_effect = OSError("Temporary storage outage")

    await IndexingCommandConsumer(indexer)._process_delivery(message, exchange)

    assert exchange.publish.await_args.kwargs["routing_key"] == QUEUE
    retry = IndexingCommand.model_validate_json(exchange.publish.await_args.args[0].body)
    assert retry == command.model_copy(update={"attempt": 2})
    message.ack.assert_awaited_once_with()
    message.nack.assert_not_awaited()
    indexer.mark_failed.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("attempt", "error", "code"),
    [
        (1, ValueError("Invalid index"), DocumentError.INDEX_FAILED),
        (MAX_ATTEMPTS, DocumentProcessingError(DocumentError.CHECKER_TIMEOUT), DocumentError.CHECKER_TIMEOUT),
    ],
)
async def test_permanent_or_exhausted_failure_is_quarantined_and_recorded(attempt, error, code):
    command, message = indexing_delivery(attempt)
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    indexer = Mock(spec=DocumentIndexer)
    indexer.index_document.side_effect = error

    await IndexingCommandConsumer(indexer)._process_delivery(message, exchange)

    assert exchange.publish.await_args.kwargs["routing_key"] == FAILED_QUEUE
    indexer.mark_failed.assert_called_once_with(command.document_id, code)
    message.ack.assert_awaited_once_with()
    message.nack.assert_not_awaited()


@pytest.mark.asyncio
async def test_failed_publication_keeps_original_delivery(monkeypatch):
    monkeypatch.setattr("consumer.RETRY_DELAY_SECONDS", 0)
    _, message = indexing_delivery(MAX_ATTEMPTS)
    exchange = Mock(publish=AsyncMock(side_effect=TimeoutError()))
    indexer = Mock(spec=DocumentIndexer)
    indexer.index_document.side_effect = OSError("Storage outage")

    await IndexingCommandConsumer(indexer)._process_delivery(message, exchange)

    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_awaited()
    indexer.mark_failed.assert_not_called()


@pytest.mark.asyncio
async def test_cancellation_waits_for_indexing_thread_before_releasing_delivery():
    # Arrange
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    finish = Event()
    command = IndexingCommand(message_id=uuid4(), message_type="delete_document", document_id=uuid4())
    exchange = Mock(publish=AsyncMock(return_value=Basic.Ack()))
    indexer = Mock(spec=DocumentIndexer)
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock(), nack=AsyncMock())

    def delete(_document_id):
        loop.call_soon_threadsafe(started.set)
        assert finish.wait(timeout=5)

    indexer.delete_document.side_effect = delete
    delivery = asyncio.create_task(IndexingCommandConsumer(indexer)._process_delivery(message, exchange))

    # Act
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        delivery.cancel()
        await asyncio.sleep(0)
        assert not delivery.done()
    finally:
        finish.set()

    # Assert
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(delivery, timeout=5)
    message.ack.assert_not_awaited()
    message.nack.assert_not_awaited()
