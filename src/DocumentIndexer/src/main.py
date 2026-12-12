import logging
import os
import sys

import pika
from sqlalchemy.orm import sessionmaker

from consumer import Consumer
from database.connection import create_db_engine
from database.schema import initialize_schema
from indexer import DocumentIndexer


def main() -> None:
    logging.basicConfig(level=logging.INFO)

    engine = create_db_engine()
    if sys.argv[1:] == ["init"]:
        initialize_schema(engine)
        return

    indexer = DocumentIndexer(sessionmaker(engine))

    credentials = pika.PlainCredentials(
        os.environ["RABBITMQ_USER"],
        os.environ["RABBITMQ_PASSWORD"],
    )

    connection_parameters = pika.ConnectionParameters(
        host=os.environ["RABBITMQ_HOST"],
        port=int(os.environ["RABBITMQ_PORT"]),
        credentials=credentials,
        heartbeat=int(os.environ["RABBITMQ_HEARTBEAT"]),
        blocked_connection_timeout=int(
            os.environ["RABBITMQ_BLOCKED_CONNECTION_TIMEOUT"]
        ),
    )

    consumer = Consumer(indexer, connection_parameters)
    consumer.run()


if __name__ == "__main__":
    main()