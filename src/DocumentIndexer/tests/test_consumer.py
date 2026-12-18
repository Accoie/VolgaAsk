import asyncio
import json
from threading import Event
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from consumer import Consumer, ProcessingCommand
from indexer import DocumentIndexer


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [
    {"message_type": "unknown"}, {"message_id": "bad"}, {"document_id": "bad"},
    {"file_path": None}, {"file_path": ""},
])
async def test_invalid_command_is_discarded_without_indexing_or_redelivery(invalid):
    document_id = uuid4()
    command = {
        "message_type": "index_document", "message_id": str(uuid4()),
        "document_id": str(document_id), "file_path": f"raw/{document_id}.pdf",
    }
    message = Mock(body=json.dumps(command | invalid).encode(), reject=AsyncMock(), ack=AsyncMock(), nack=AsyncMock())
    indexer = Mock(spec=DocumentIndexer)

    await Consumer(indexer)._process_delivery(message)

    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    message.nack.assert_not_awaited()
    indexer.index_document.assert_not_called()
    indexer.delete_document.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("message_type", ["index_document", "delete_document"])
async def test_consumer_routes_valid_command_and_acks_delivery(message_type):
    # Arrange
    document_id = uuid4()
    file_path = f"raw/{document_id}.pdf"
    command = ProcessingCommand(
        message_id=uuid4(), message_type=message_type, document_id=document_id, file_path=file_path,
    )
    indexer = Mock(spec=DocumentIndexer)
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock())
    expected_calls = {
        "index_document": call.index_document(document_id, file_path),
        "delete_document": call.delete_document(document_id),
    }

    # Act
    await Consumer(indexer)._process_delivery(message)

    # Assert
    assert indexer.method_calls == [expected_calls[message_type]]
    message.ack.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_consumer_requeues_delivery_when_indexing_raises(monkeypatch):
    # Arrange
    monkeypatch.setattr("consumer.RETRY_DELAY_SECONDS", 0)
    document_id = uuid4()
    command = ProcessingCommand(
        message_id=uuid4(), message_type="index_document", document_id=document_id,
        file_path=f"raw/{document_id}.pdf",
    )
    indexer = Mock(spec=DocumentIndexer)
    indexer.index_document.side_effect = OSError("Temporary storage outage")
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock(), nack=AsyncMock())

    # Act
    await Consumer(indexer)._process_delivery(message)

    # Assert
    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancellation_waits_for_indexing_thread_before_releasing_delivery():
    # Arrange
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    finish = Event()
    command = ProcessingCommand(message_id=uuid4(), message_type="delete_document", document_id=uuid4())
    indexer = Mock(spec=DocumentIndexer)
    message = Mock(body=command.model_dump_json().encode(), ack=AsyncMock(), nack=AsyncMock())

    def delete(_document_id):
        loop.call_soon_threadsafe(started.set)
        assert finish.wait(timeout=5)

    indexer.delete_document.side_effect = delete
    delivery = asyncio.create_task(Consumer(indexer)._process_delivery(message))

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
