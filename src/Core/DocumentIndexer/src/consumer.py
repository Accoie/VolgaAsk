import asyncio
from typing import Literal, Self
from uuid import UUID

import httpx
from aio_pika import DeliveryMode, Message
from aio_pika.abc import AbstractExchange, AbstractIncomingMessage, AbstractRobustConnection
from aio_pika.exceptions import AMQPError, ChannelInvalidStateError
from indexer import DocumentIndexer
from pamqp.commands import Basic
from pipeline import DocumentError, DocumentProcessingError
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeout
from volgaask_logging import get_logger

QUEUE = "document_processing"
FAILED_QUEUE = f"{QUEUE}_failed"
MAX_ATTEMPTS = 3
PUBLISH_TIMEOUT_SECONDS = 30
DELIVERY_TIMEOUT_MS = 2 * 60 * 60 * 1000
RETRY_DELAY_SECONDS = 5
logger = get_logger(__name__)


class IndexingCommand(BaseModel):
    message_id: UUID
    message_type: Literal["index_document", "delete_document"]
    document_id: UUID
    file_path: str | None = None
    attempt: int = Field(default=1, ge=1, le=MAX_ATTEMPTS, strict=True)

    @model_validator(mode="after")
    def validate_legacy_path(self) -> Self:
        if self.file_path is not None and self.file_path != f"raw/{self.document_id}.pdf":
            raise ValueError("Путь к PDF не соответствует документу.")
        return self


class IndexingCommandConsumer:
    def __init__(self, indexer: DocumentIndexer) -> None:
        self._indexer = indexer

    async def run(self, connection: AbstractRobustConnection) -> None:
        """Выполняет одну команду за раз, в том числе после переподключения."""
        async with connection.channel(publisher_confirms=True, on_return_raises=True) as channel:
            commands = await channel.declare_queue(QUEUE, durable=True, arguments={
                "x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
            })
            await channel.declare_queue(FAILED_QUEUE, durable=True)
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
            command = IndexingCommand.model_validate_json(message.body)
        except ValidationError:
            logger.warning("Отклонена команда RabbitMQ с некорректным форматом")
            await forward_delivery(message, exchange, FAILED_QUEUE, message.body)
            return

        processing = asyncio.create_task(asyncio.to_thread(self._execute_indexing_command, command))
        try:
            await asyncio.shield(processing)
        except asyncio.CancelledError:
            # Остановка asyncio не прерывает запись в БД или работу с файлом в потоке.
            try:
                await processing
            except Exception:
                logger.exception("Команда %s завершилась ошибкой при остановке", command.message_id)
            raise
        except Exception as error:
            logger.exception("Ошибка команды %s, попытка %d", command.message_id, command.attempt)
            await self._handle_failure(command, error, message, exchange)
            return
        await message.ack()

    async def _handle_failure(
        self, command: IndexingCommand, error: Exception, message: AbstractIncomingMessage, exchange: AbstractExchange,
    ) -> None:
        if command.attempt < MAX_ATTEMPTS and is_retryable_failure(error):
            await asyncio.sleep(RETRY_DELAY_SECONDS)
            retry = command.model_copy(update={"attempt": command.attempt + 1})
            await forward_delivery(message, exchange, QUEUE, retry.model_dump_json().encode())
            return

        code = classify_indexing_failure(command, error)
        if not await publish(exchange, FAILED_QUEUE, message.body):
            await return_delivery(message)
            return
        try:
            await asyncio.to_thread(self._indexer.mark_failed, command.document_id, code)
        except Exception:
            logger.exception("Команда %s сохранена в %s, запись статуса не удалась", command.message_id, FAILED_QUEUE)
        await message.ack()

    def _execute_indexing_command(self, command: IndexingCommand) -> None:
        match command.message_type:
            case "index_document":
                self._indexer.index_document(command.document_id, command.file_path)
            case "delete_document":
                self._indexer.delete_document(command.document_id)


def is_retryable_failure(error: Exception) -> bool:
    if isinstance(error, DocumentProcessingError):
        return error.retryable
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code >= 500 or error.response.status_code in {408, 429}
    return isinstance(error, (OSError, httpx.TransportError, OperationalError, DatabaseTimeout))


def classify_indexing_failure(command: IndexingCommand, error: Exception) -> DocumentError:
    if command.message_type == "delete_document":
        return DocumentError.DELETE_FAILED
    if isinstance(error, DocumentProcessingError):
        return error.code
    return DocumentError.INDEX_FAILED


async def forward_delivery(
    message: AbstractIncomingMessage, exchange: AbstractExchange, queue: str, body: bytes,
) -> None:
    if await publish(exchange, queue, body):
        await message.ack()
    else:
        await return_delivery(message)


async def publish(exchange: AbstractExchange, queue: str, body: bytes) -> bool:
    """Подтверждаем исходную доставку только после приёма копии брокером."""
    outgoing = Message(body, content_type="application/json", delivery_mode=DeliveryMode.PERSISTENT)
    try:
        confirmation = await exchange.publish(
            outgoing, routing_key=queue, mandatory=True, timeout=PUBLISH_TIMEOUT_SECONDS,
        )
    except (AMQPError, ChannelInvalidStateError, OSError):
        logger.warning("RabbitMQ не подтвердил публикацию в %s", queue)
        return False
    return isinstance(confirmation, Basic.Ack)


async def return_delivery(message: AbstractIncomingMessage) -> None:
    await asyncio.sleep(RETRY_DELAY_SECONDS)
    if not message.channel.is_closed:
        await message.nack(requeue=True)
