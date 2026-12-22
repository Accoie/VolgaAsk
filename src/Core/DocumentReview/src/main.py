import asyncio
import logging
import os
import signal
import sys
from contextlib import suppress
from pathlib import Path

from aio_pika import connect_robust

from .consumer import ReviewCommandConsumer
from .review_result_repository import ReviewResultRepository
from .document_review_service import DocumentReviewService

HEARTBEAT_SECONDS = 30
CONNECT_TIMEOUT_SECONDS = 30
RECONNECT_INTERVAL_SECONDS = 5


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    loop = asyncio.get_running_loop()
    worker = asyncio.current_task()
    if sys.platform != "win32" and worker is not None:
        loop.add_signal_handler(signal.SIGTERM, worker.cancel)

    connection = await connect_robust(
        host=os.environ["RABBITMQ_HOST"],
        port=int(os.environ["RABBITMQ_PORT"]),
        login=os.environ["RABBITMQ_USER"], password=os.environ["RABBITMQ_PASSWORD"],
        heartbeat=HEARTBEAT_SECONDS,
        timeout=CONNECT_TIMEOUT_SECONDS, reconnect_interval=RECONNECT_INTERVAL_SECONDS, fail_fast=False,
    )
    async with connection:
        result_repository = ReviewResultRepository(Path(os.environ["REVIEW_RESULTS_PATH"]))
        await ReviewCommandConsumer(DocumentReviewService(), result_repository).run(connection)


if __name__ == "__main__":
    with suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(main())
