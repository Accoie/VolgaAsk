import asyncio
import signal
import sys
from contextlib import suppress

import httpx
from consumer import IndexingCommandConsumer
from database.schema import initialize_schema
from indexer import DocumentIndexer
from knowledge_database import create_db_engine
from llm.embeddings import EmbeddingsOptions
from rabbitmq import RabbitMQOptions, connect_to_broker
from settings import IndexerOptions
from sqlalchemy.orm import sessionmaker
from volgaask_logging import configure_logging, get_logger

HEALTH_RETRY_SECONDS = 5
logger = get_logger(__name__)


async def main() -> None:
    configure_logging()

    ready_file = IndexerOptions.from_environment().schema_ready_file
    engine = create_db_engine()
    try:
        await asyncio.to_thread(initialize_schema, engine)
        if ready_file:
            ready_file.touch()
        logger.info("Схема базы знаний готова")
        await wait_for_embeddings(EmbeddingsOptions.from_environment())
        await run_worker(DocumentIndexer(sessionmaker(engine)))
    finally:
        engine.dispose()
        if ready_file:
            ready_file.unlink(missing_ok=True)


async def wait_for_embeddings(options: EmbeddingsOptions) -> None:
    """Не расходует попытки обработки команд, пока загружается модель."""
    async with httpx.AsyncClient(base_url=str(options.url)) as client:
        while True:
            try:
                response = await client.get("/health")
                response.raise_for_status()
                return
            except httpx.HTTPError:
                logger.info("Ожидание готовности Embeddings")
                await asyncio.sleep(HEALTH_RETRY_SECONDS)


async def run_worker(indexer: DocumentIndexer) -> None:
    loop = asyncio.get_running_loop()
    worker = asyncio.current_task()
    if sys.platform != "win32" and worker is not None:
        loop.add_signal_handler(signal.SIGTERM, lambda: worker.cancel() if not worker.cancelling() else None)

    connection = await connect_to_broker(RabbitMQOptions.from_environment())
    async with connection:
        await IndexingCommandConsumer(indexer).run(connection)


if __name__ == "__main__":
    with suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(main())
