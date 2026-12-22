import asyncio
import logging
import sqlite3
from uuid import uuid5

from aio_pika import DeliveryMode, Message
from aio_pika.abc import AbstractExchange, AbstractIncomingMessage, AbstractRobustConnection
from aio_pika.exceptions import AMQPError, ChannelInvalidStateError
from pamqp.commands import Basic
from pydantic import ValidationError

from .document_review_service import DocumentReviewService
from .review_result_repository import ReviewRequestMismatchError, ReviewResultRepository
from .schemas import ReviewCommand, ReviewResult

COMMAND_QUEUE = "document_review"
RESULT_QUEUE = "document_review_results"
DELIVERY_TIMEOUT_MS = 30 * 60 * 1000
PUBLISH_TIMEOUT_SECONDS = 30
RETRY_DELAY_SECONDS = 5
logger = logging.getLogger(__name__)


class ReviewCommandConsumer:
    def __init__(self, service: DocumentReviewService, result_repository: ReviewResultRepository) -> None:
        self._result_repository = result_repository
        self._review_service = service

    async def run(self, connection: AbstractRobustConnection) -> None:
        """Обрабатывает команды последовательно, включая повторные доставки."""
        async with connection.channel(publisher_confirms=True, on_return_raises=True) as channel:
            arguments = {"x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS}
            commands = await channel.declare_queue(COMMAND_QUEUE, durable=True, arguments=arguments)
            await channel.declare_queue(RESULT_QUEUE, durable=True, arguments=arguments)
            await channel.set_qos(prefetch_count=1)
            deliveries: asyncio.Queue[AbstractIncomingMessage] = asyncio.Queue()
            await commands.consume(deliveries.put, no_ack=False)
            while True:
                message = await deliveries.get()
                try:
                    if not message.channel.is_closed:
                        await self._process_delivery(message, channel.default_exchange)
                except (AMQPError, ChannelInvalidStateError, OSError):
                    logger.warning("Доставка команды прервалась. RabbitMQ восстановит неподтверждённое сообщение.")

    async def _process_delivery(self, message: AbstractIncomingMessage, exchange: AbstractExchange) -> None:
        try:
            command = ReviewCommand.model_validate_json(message.body)
        except ValidationError:
            logger.warning("Отклонена некорректная команда проверки документа")
            await message.reject(requeue=False)
            return

        try:
            result = await self._load_or_run_review(command)
        except ReviewRequestMismatchError:
            logger.warning("Несогласованная команда проверки %s", command.message_id)
            await message.reject(requeue=False)
            return
        except sqlite3.Error:
            logger.exception("Недоступен журнал проверок")
            await asyncio.sleep(RETRY_DELAY_SECONDS)
            await message.nack(requeue=True)
            return
        if message.channel.is_closed:
            return
        try:
            confirmation = await self._publish_review_result(exchange, result)
        except (AMQPError, ChannelInvalidStateError, OSError):
            confirmation = False
        if confirmation:
            try:
                await asyncio.to_thread(self._result_repository.mark_published, result)
            except sqlite3.Error:
                logger.exception("Не удалось отметить опубликованный результат")
            await message.ack()
            return

        logger.warning("Результат проверки %s не подтверждён RabbitMQ", command.message_id)
        await asyncio.sleep(RETRY_DELAY_SECONDS)
        await message.nack(requeue=True)

    async def _load_or_run_review(self, command: ReviewCommand) -> ReviewResult:
        saved = await asyncio.to_thread(self._result_repository.find_review_result, command)
        if saved is not None:
            return saved
        status, report = await self._review_service.review_stored_document(
            command.chat_id, command.file_id, allow_external=command.allow_external,
        )
        result = ReviewResult(
            message_id=uuid5(command.message_id, RESULT_QUEUE), request_id=command.message_id,
            turn_id=command.turn_id, chat_id=command.chat_id, file_id=command.file_id,
            status=status, report=report,
        )
        await asyncio.to_thread(self._result_repository.save_review_result, command, result)
        return result

    @staticmethod
    async def _publish_review_result(exchange: AbstractExchange, result: ReviewResult) -> bool:
        confirmation = await exchange.publish(
            Message(
                result.model_dump_json().encode(), delivery_mode=DeliveryMode.PERSISTENT,
                content_type="application/json", message_id=str(result.message_id), correlation_id=str(result.request_id),
            ),
            routing_key=RESULT_QUEUE, mandatory=True, timeout=PUBLISH_TIMEOUT_SECONDS,
        )
        return isinstance(confirmation, Basic.Ack)
