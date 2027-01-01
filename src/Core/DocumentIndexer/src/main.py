import asyncio
import signal
import sys
from contextlib import suppress

from consumer import IndexingCommandConsumer
from database.schema import initialize_schema
from indexer import DocumentIndexer
from knowledge_database import create_db_engine
from rabbitmq import RabbitMQOptions, connect_to_broker
from sqlalchemy.orm import sessionmaker
from volgaask_logging import configure_logging


async def main() -> None:
    configure_logging()

    engine = create_db_engine()
    try:
        if sys.argv[1:] == ["init"]:
            await asyncio.to_thread(initialize_schema, engine)
            return
        await run_worker(DocumentIndexer(sessionmaker(engine)))
    finally:
        engine.dispose()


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
