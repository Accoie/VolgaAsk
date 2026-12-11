import logging
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from typing import Literal, Self
from uuid import UUID

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError
from pydantic import BaseModel, ValidationError, model_validator

QUEUE = "document_processing"
HEARTBEAT_SECONDS = 30
DELIVERY_TIMEOUT_MS = 2 * 60 * 60 * 1000
RETRY_DELAY_SECONDS = 5
logger = logging.getLogger(__name__)


class ProcessingCommand(BaseModel):
    message_id: UUID
    message_type: Literal["index_document", "delete_document"]
    document_id: UUID
    file_path: str | None = None

    @model_validator(mode="after")
    def require_indexing_path(self) -> Self:
        if self.message_type == "index_document" and not self.file_path:
            raise ValueError("Команда индексации должна содержать путь к PDF.")
        return self


def consume(process: Callable[[ProcessingCommand], None]) -> None:
    """Восстанавливает соединение и обрабатывает команды по одной."""
    host = os.getenv("RABBITMQ_HOST", "rabbitmq")
    credentials = pika.PlainCredentials(os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"])
    parameters = pika.ConnectionParameters(
        host=host, port=int(os.getenv("RABBITMQ_PORT", "5672")), credentials=credentials,
        heartbeat=HEARTBEAT_SECONDS, blocked_connection_timeout=30,
    )
    while True:
        try:
            # При потере связи ждём завершения операции перед новой доставкой.
            with ThreadPoolExecutor(max_workers=1) as processing, pika.BlockingConnection(parameters) as connection:
                consume_deliveries(connection, processing, process)
        except (AMQPError, OSError):
            logger.exception("Соединение с RabbitMQ прервано")
            sleep(RETRY_DELAY_SECONDS)


def consume_deliveries(
    connection: pika.BlockingConnection,
    processing: ThreadPoolExecutor,
    process: Callable[[ProcessingCommand], None],
) -> None:
    """Читает по одной неподтверждённой доставке из очереди."""
    channel = connection.channel()
    channel.queue_declare(
        QUEUE, durable=True, arguments={"x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS}
    )
    channel.basic_qos(prefetch_count=1)
    for delivery, _, body in channel.consume(QUEUE, auto_ack=False, inactivity_timeout=1):
        if delivery is None:
            continue
        delivery_tag = delivery.delivery_tag
        if delivery_tag is None:
            raise AMQPError("RabbitMQ не передал идентификатор доставки.")
        process_delivery(connection, channel, delivery_tag, body, processing, process)


def process_delivery(
    connection: pika.BlockingConnection,
    channel: BlockingChannel,
    delivery_tag: int,
    body: bytes | None,
    processing: ThreadPoolExecutor,
    process: Callable[[ProcessingCommand], None],
) -> None:
    """Обрабатывает команду, поддерживая heartbeat до получения результата."""
    command = parse_processing_command(body)
    if command is None:
        channel.basic_reject(delivery_tag, requeue=False)
        return

    processing_result = processing.submit(process, command)
    while not processing_result.done():
        connection.process_data_events(time_limit=1)

    try:
        processing_result.result()
    except Exception:
        logger.exception("Повтор команды %s для документа %s", command.message_id, command.document_id)
        connection.sleep(RETRY_DELAY_SECONDS)
        channel.basic_nack(delivery_tag, requeue=True)
        return
    channel.basic_ack(delivery_tag)


def parse_processing_command(body: bytes | None) -> ProcessingCommand | None:
    """Проверяет тело доставки перед передачей команды воркеру."""
    if body is None:
        return None
    try:
        return ProcessingCommand.model_validate_json(body)
    except ValidationError:
        logger.warning("Отклонена команда RabbitMQ с некорректным форматом")
        return None
