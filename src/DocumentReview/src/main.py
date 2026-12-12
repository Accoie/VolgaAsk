import logging
import os

import pika

from .consumer import Consumer
from .document_review_service import DocumentReviewService

HEARTBEAT_SECONDS = 30
BLOCKED_CONNECTION_TIMEOUT_SECONDS = 30


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parameters = pika.ConnectionParameters(
        host=os.environ["RABBITMQ_HOST"],
        port=int(os.environ["RABBITMQ_PORT"]),
        credentials=pika.PlainCredentials(os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"]),
        heartbeat=HEARTBEAT_SECONDS,
        blocked_connection_timeout=BLOCKED_CONNECTION_TIMEOUT_SECONDS,
    )
    Consumer(DocumentReviewService(), parameters).run()


if __name__ == "__main__":
    main()
