import asyncio
import signal
import sys
from contextlib import suppress

from rabbitmq import RabbitMQOptions, connect_to_broker
from volgaask_logging import configure_logging

from .consumer import ReviewCommandConsumer
from .document_review_service import DocumentReviewService


async def main() -> None:
    configure_logging()
    loop = asyncio.get_running_loop()
    worker = asyncio.current_task()
    if sys.platform != "win32" and worker is not None:
        loop.add_signal_handler(signal.SIGTERM, worker.cancel)

    connection = await connect_to_broker(RabbitMQOptions.from_environment())
    async with connection:
        consumer = ReviewCommandConsumer(DocumentReviewService())
        await consumer.run(connection)


if __name__ == "__main__":
    with suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(main())
