import logging
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from uuid import uuid5

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError
from pydantic import ValidationError

from .document_review_service import DocumentReviewService
from .schemas import ReviewCommand, ReviewResult

COMMAND_QUEUE = "document_review"
RESULT_QUEUE = "document_review_results"
DELIVERY_TIMEOUT_MS = 30 * 60 * 1000
RECONNECT_DELAY_SECONDS = 5
logger = logging.getLogger(__name__)


class Consumer:
    def __init__(self, service: DocumentReviewService, parameters: pika.ConnectionParameters) -> None:
        self._service = service
        self._parameters = parameters

    def run(self) -> None:
        """Подключается к RabbitMQ и восстанавливает соединение после сбоя."""
        while True:
            try:
                with (
                    ThreadPoolExecutor(max_workers=1) as processing,
                    pika.BlockingConnection(self._parameters) as connection,
                ):
                    self._consume(connection, processing)
            except (AMQPError, OSError):
                logger.exception("Соединение с очередью проверки документов прервано")
            sleep(RECONNECT_DELAY_SECONDS)

    def _consume(self, connection: pika.BlockingConnection, processing: ThreadPoolExecutor) -> None:
        """Получает по одной неподтверждённой команде."""
        channel = connection.channel()
        self._configure_channel(channel)
        for delivery, _, body in channel.consume(COMMAND_QUEUE, auto_ack=False, inactivity_timeout=1):
            if delivery is None:
                continue
            delivery_tag = delivery.delivery_tag
            if delivery_tag is None:
                raise AMQPError("RabbitMQ не передал идентификатор доставки.")
            self._process_delivery(connection, channel, processing, delivery_tag, body)

    @staticmethod
    def _configure_channel(channel: BlockingChannel) -> None:
        for queue in (COMMAND_QUEUE, RESULT_QUEUE):
            channel.queue_declare(queue, durable=True, arguments={
                "x-single-active-consumer": True,
                "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
            })
        channel.basic_qos(prefetch_count=1)
        channel.confirm_delivery()

    def _process_delivery(
        self, connection: pika.BlockingConnection, channel: BlockingChannel,
        processing: ThreadPoolExecutor, delivery_tag: int, body: bytes | None,
    ) -> None:
        try:
            command = ReviewCommand.model_validate_json(body) if body is not None else None
        except ValidationError:
            command = None
        if command is None:
            logger.warning("Отклонена некорректная команда проверки документа")
            channel.basic_reject(delivery_tag, requeue=False)
            return

        future = processing.submit(
            self._service.review_stored_document, command.chat_id, command.file_id, allow_external=True,
        )
        while not future.done():
            connection.process_data_events(time_limit=1)

        status, report = future.result()
        result = ReviewResult(
            message_id=uuid5(command.message_id, RESULT_QUEUE), request_id=command.message_id,
            turn_id=command.turn_id, chat_id=command.chat_id, file_id=command.file_id,
            status=status, report=report,
        )
        self._publish_result(channel, result)
        channel.basic_ack(delivery_tag)

    @staticmethod
    def _publish_result(channel: BlockingChannel, result: ReviewResult) -> None:
        channel.basic_publish(
            exchange="", routing_key=RESULT_QUEUE, mandatory=True,
            body=result.model_dump_json().encode(),
            properties=pika.BasicProperties(
                delivery_mode=pika.DeliveryMode.Persistent, content_type="application/json",
                message_id=str(result.message_id), correlation_id=str(result.request_id),
            ),
        )
