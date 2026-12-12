from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, call
from uuid import uuid4

import pika
import pytest
from pydantic import ValidationError

from consumer import Consumer, ProcessingCommand
from indexer import DocumentIndexer


def test_command_requires_supported_type_and_ids():
    # Act & Assert
    with pytest.raises(ValidationError):
        ProcessingCommand.model_validate_json(b'{"message_type":"other","message_id":"bad","document_id":"bad"}')


def test_indexing_command_requires_file_path():
    # Act & Assert
    with pytest.raises(ValidationError, match="путь к PDF"):
        ProcessingCommand(message_id=uuid4(), message_type="index_document", document_id=uuid4())


@pytest.mark.parametrize("message_type", ["index_document", "delete_document"])
def test_consumer_routes_valid_command_and_acks_delivery(message_type):
    # Arrange
    document_id = uuid4()
    file_path = f"raw/{document_id}.pdf"
    command = ProcessingCommand(
        message_id=uuid4(), message_type=message_type, document_id=document_id, file_path=file_path,
    )
    indexer = Mock(spec=DocumentIndexer)
    consumer = Consumer(indexer, pika.ConnectionParameters())
    connection, channel = Mock(), Mock()
    expected_calls = {
        "index_document": call.index_document(document_id, file_path),
        "delete_document": call.delete_document(document_id),
    }

    # Act
    with ThreadPoolExecutor(max_workers=1) as executor:
        consumer._process_delivery(connection, channel, 1, command.model_dump_json().encode(), executor)

    # Assert
    assert indexer.method_calls == [expected_calls[message_type]]
    assert channel.method_calls == [call.basic_ack(1)]


def test_consumer_requeues_delivery_when_indexing_raises():
    # Arrange
    document_id = uuid4()
    command = ProcessingCommand(
        message_id=uuid4(), message_type="index_document", document_id=document_id,
        file_path=f"raw/{document_id}.pdf",
    )
    indexer = Mock(spec=DocumentIndexer)
    indexer.index_document.side_effect = OSError("Temporary storage outage")
    consumer = Consumer(indexer, pika.ConnectionParameters())
    connection, channel = Mock(), Mock()

    # Act
    with ThreadPoolExecutor(max_workers=1) as executor:
        consumer._process_delivery(connection, channel, 1, command.model_dump_json().encode(), executor)

    # Assert
    assert channel.method_calls == [call.basic_nack(1, requeue=True)]
