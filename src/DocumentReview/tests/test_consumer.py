import json
from unittest.mock import Mock
from uuid import uuid4

import pika
import pytest
from pika.exceptions import NackError

from document_review.consumer import RESULT_QUEUE, Consumer


@pytest.fixture
def command():
    return {
        "message_id": str(uuid4()), "message_type": "review_document", "turn_id": 1,
        "chat_id": str(uuid4()), "file_id": str(uuid4()),
    }


def test_consumer_publishes_persistent_result_before_acknowledging_command(command):
    # Arrange
    service = Mock()
    connection = Mock()
    channel = Mock()
    processing = Mock()
    processing.submit.return_value.done.side_effect = [False, True]
    processing.submit.return_value.result.return_value = ("completed", "Результат проверки")
    consumer = Consumer(service, pika.ConnectionParameters())

    # Act
    consumer._process_delivery(connection, channel, processing, 1, json.dumps(command).encode())

    # Assert
    connection.process_data_events.assert_called_once_with(time_limit=1)
    assert [call[0] for call in channel.mock_calls] == ["basic_publish", "basic_ack"]
    published = channel.basic_publish.call_args.kwargs
    result = json.loads(published["body"])
    assert published["routing_key"] == RESULT_QUEUE
    assert published["mandatory"]
    assert published["properties"].delivery_mode == pika.DeliveryMode.Persistent
    assert result["request_id"] == command["message_id"]
    assert result["turn_id"] == command["turn_id"]
    assert result["chat_id"] == command["chat_id"]
    assert result["file_id"] == command["file_id"]
    assert result["status"] == "completed"
    assert result["report"] == "Результат проверки"
    assert processing.submit.call_args.kwargs == {"allow_external": True}


def test_consumer_leaves_command_unacknowledged_if_result_publication_fails(command):
    # Arrange
    channel = Mock()
    channel.basic_publish.side_effect = NackError([])
    processing = Mock()
    processing.submit.return_value.result.return_value = ("failed", "Документ не найден.")
    consumer = Consumer(Mock(), pika.ConnectionParameters())

    # Act & Assert
    with pytest.raises(NackError):
        consumer._process_delivery(Mock(), channel, processing, 1, json.dumps(command).encode())
    channel.basic_ack.assert_not_called()


def test_consumer_rejects_malformed_command_without_running_review():
    # Arrange
    channel = Mock()
    processing = Mock()
    consumer = Consumer(Mock(), pika.ConnectionParameters())

    # Act
    consumer._process_delivery(Mock(), channel, processing, 1, b'{}')

    # Assert
    channel.basic_reject.assert_called_once_with(1, requeue=False)
    channel.basic_publish.assert_not_called()
    processing.submit.assert_not_called()
