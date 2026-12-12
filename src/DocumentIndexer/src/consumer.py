import logging
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from typing import Literal, Self
from uuid import UUID

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError
from pydantic import BaseModel, ValidationError, model_validator

from indexer import DocumentIndexer

QUEUE = "document_processing"
DELIVERY_TIMEOUT_MS = 2 * 60 * 60 * 1000
RETRY_DELAY_SECONDS = 5
MISSING_DELIVERY_TAG = "RabbitMQ не передал идентификатор доставки."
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


class Consumer:
    """Обрабатывает команды RabbitMQ последовательно."""

    def __init__(self, indexer: DocumentIndexer, connection_parameters: pika.ConnectionParameters) -> None:
        self._indexer = indexer
        self._connection_parameters = connection_parameters

    def run(self) -> None:
        """Подключается к RabbitMQ и восстанавливает соединение при сбое."""
        while True:
            try:
                # При потере связи ждём завершения операции перед новой доставкой.
                with (
                    ThreadPoolExecutor(max_workers=1) as executor,
                    pika.BlockingConnection(self._connection_parameters) as connection,
                ):
                    self._consume(connection, executor)
            except (AMQPError, OSError):
                logger.exception("Соединение с RabbitMQ прервано")
                sleep(RETRY_DELAY_SECONDS)

    def _consume(self, connection: pika.BlockingConnection, executor: ThreadPoolExecutor) -> None:
        """Читает по одной неподтверждённой доставке из очереди."""
        channel = connection.channel()
        self._configure_channel(channel)
        for delivery, _, body in channel.consume(QUEUE, auto_ack=False, inactivity_timeout=1):
            if delivery is None:
                continue
            delivery_tag = delivery.delivery_tag
            if delivery_tag is None:
                raise AMQPError(MISSING_DELIVERY_TAG)
            self._process_delivery(connection, channel, delivery_tag, body, executor)

    @staticmethod
    def _configure_channel(channel: BlockingChannel) -> None:
        """Подготавливает постоянную очередь для последовательной обработки."""
        channel.queue_declare(
            QUEUE, durable=True, arguments={"x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS},
        )
        channel.basic_qos(prefetch_count=1)

    def _process_delivery(
        self,
        connection: pika.BlockingConnection,
        channel: BlockingChannel,
        delivery_tag: int,
        body: bytes | None,
        executor: ThreadPoolExecutor,
    ) -> None:
        """Поддерживает heartbeat и подтверждает доставку по результату обработки."""
        command = parse_processing_command(body)
        if command is None:
            channel.basic_reject(delivery_tag, requeue=False)
            return

        processing_result = executor.submit(self._execute_command, command)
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

    def _execute_command(self, command: ProcessingCommand) -> None:
        """Передаёт проверенную команду операции индексатора."""
        match command.message_type:
            case "index_document":
                self._indexer.index_document(command.document_id, command.file_path)
            case "delete_document":
                self._indexer.delete_document(command.document_id)


def parse_processing_command(body: bytes | None) -> ProcessingCommand | None:
    """Проверяет тело доставки перед передачей команды воркеру."""
    if body is None:
        return None
    try:
        return ProcessingCommand.model_validate_json(body)
    except ValidationError:
        logger.warning("Отклонена команда RabbitMQ с некорректным форматом")
        return None
