import asyncio
import logging
import os
import signal
import sys
from contextlib import suppress

from aio_pika import connect_robust
from sqlalchemy.orm import sessionmaker

from consumer import IndexingCommandConsumer
from knowledge_database import create_db_engine
from database.schema import initialize_schema
from indexer import DocumentIndexer

HEARTBEAT_SECONDS = 30
CONNECT_TIMEOUT_SECONDS = 30
RECONNECT_INTERVAL_SECONDS = 5


async def main() -> None:
    logging.basicConfig(level=logging.INFO)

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

    connection = await connect_robust(
        host=os.environ["RABBITMQ_HOST"],
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        login=os.environ["RABBITMQ_USER"], password=os.environ["RABBITMQ_PASSWORD"],
        heartbeat=int(os.getenv("RABBITMQ_HEARTBEAT", str(HEARTBEAT_SECONDS))),
        timeout=CONNECT_TIMEOUT_SECONDS, reconnect_interval=RECONNECT_INTERVAL_SECONDS, fail_fast=False,
    )
    async with connection:
        await IndexingCommandConsumer(indexer).run(connection)


if __name__ == "__main__":
    with suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(main())
