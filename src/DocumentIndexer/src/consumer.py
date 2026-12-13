import asyncio
import logging
from typing import Literal, Self
from uuid import UUID

from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from aio_pika.exceptions import AMQPError, ChannelInvalidStateError
from pydantic import BaseModel, ValidationError, model_validator

from indexer import DocumentIndexer

QUEUE = "document_processing"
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


class Consumer:
    def __init__(self, indexer: DocumentIndexer) -> None:
        self._indexer = indexer

    async def run(self, connection: AbstractRobustConnection) -> None:
        """Выполняет одну команду за раз, в том числе после переподключения."""
        async with connection.channel() as channel:
            commands = await channel.declare_queue(QUEUE, durable=True, arguments={
                "x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
            })
            await channel.set_qos(prefetch_count=1)
            deliveries: asyncio.Queue[AbstractIncomingMessage] = asyncio.Queue()
            await commands.consume(deliveries.put, no_ack=False)
            while True:
                message = await deliveries.get()
                try:
                    if not message.channel.is_closed:
                        await self._process_delivery(message)
                except (AMQPError, ChannelInvalidStateError, OSError):
                    logger.warning("Доставка команды прервалась. RabbitMQ восстановит неподтверждённое сообщение.")

    async def _process_delivery(self, message: AbstractIncomingMessage) -> None:
        try:
            command = ProcessingCommand.model_validate_json(message.body)
        except ValidationError:
            logger.warning("Отклонена команда RabbitMQ с некорректным форматом")
            await message.reject(requeue=False)
            return

        processing = asyncio.create_task(asyncio.to_thread(self._execute_command, command))
        try:
            await asyncio.shield(processing)
        except asyncio.CancelledError:
            # Остановка asyncio не прерывает запись в БД или работу с файлом в потоке.
            try:
                await processing
            except Exception:
                logger.exception("Команда %s завершилась ошибкой при остановке", command.message_id)
            raise
        except Exception:
            logger.exception("Повтор команды %s для документа %s", command.message_id, command.document_id)
            await asyncio.sleep(RETRY_DELAY_SECONDS)
            await message.nack(requeue=True)
            return
        await message.ack()

    def _execute_command(self, command: ProcessingCommand) -> None:
        match command.message_type:
            case "index_document":
                self._indexer.index_document(command.document_id, command.file_path)
            case "delete_document":
                self._indexer.delete_document(command.document_id)
