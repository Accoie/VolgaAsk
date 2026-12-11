import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pika
import pytest
from sqlalchemy import func, select

from consumer import DELIVERY_TIMEOUT_MS, QUEUE
from database.models import Chunk, Document
from storage import original_path
from test_processing import register_pdf

WORKER_SCRIPT = """
import os
import time
from pathlib import Path
from pika.exceptions import AMQPConnectionError
from sqlalchemy.orm import sessionmaker
import consumer
import worker
from database.connection import create_db_engine

consumer.HEARTBEAT_SECONDS = 2

reconnect = os.getenv("TEST_RECONNECT_DIR")
if reconnect:
    directory = Path(reconnect)
    open_connection = consumer.pika.BlockingConnection

    def interrupt_connection(parameters):
        if (directory / "disconnected").exists():
            if not (directory / "finished").exists():
                (directory / "reconnected_early").touch()
            (directory / "reconnected").touch()
        connection = open_connection(parameters)
        handle_events = connection.process_data_events

        def drop_connection(time_limit):
            disconnected = directory / "disconnected"
            if (directory / "started").exists() and not disconnected.exists():
                disconnected.touch()
                raise AMQPConnectionError("Simulated connection loss")
            return handle_events(time_limit=time_limit)

        connection.process_data_events = drop_connection
        return connection

    consumer.pika.BlockingConnection = interrupt_connection
    consumer.RETRY_DELAY_SECONDS = 0

def fixture_pipeline(path):
    if marker := os.getenv("TEST_PROCESSING_MARKER"):
        Path(marker).touch()
        time.sleep(60)
    if reconnect:
        (directory / "started").touch()
        while not (directory / "disconnected").exists():
            time.sleep(0.01)
        time.sleep(0.5)
    return [{"text": "Test", "chunk_index": 0, "embedding": [1.0] * 768}], False

worker.process_pdf = fixture_pipeline
indexer = worker.DocumentIndexer(sessionmaker(create_db_engine()))

def process(command):
    indexer.process_command(command)
    if reconnect:
        (directory / "finished").touch()

consumer.consume(process)
"""


@pytest.fixture
def worker_environment(initialized_database, tmp_path):
    url = os.getenv("TEST_RABBITMQ_URL")
    if not url:
        pytest.skip("Set TEST_RABBITMQ_URL for RabbitMQ integration tests.")
    _, schema = initialized_database
    fields = pika.URLParameters(url)
    credentials = fields.credentials
    assert isinstance(credentials, pika.PlainCredentials)
    return fields, {
        **os.environ,
        "DATABASE_URL": os.environ["TEST_KB_DATABASE_URL"],
        "PGOPTIONS": f"-c search_path={schema},public",
        "PYTHONPATH": str(Path(__file__).parents[1] / "src"),
        "KB_ROOT": str(tmp_path),
        "RABBITMQ_HOST": fields.host,
        "RABBITMQ_PORT": str(fields.port),
        "RABBITMQ_USER": credentials.username,
        "RABBITMQ_PASSWORD": credentials.password,
    }


def test_worker_restart_redelivers_and_duplicate_commands_are_safe(worker_environment, indexer, tmp_path):
    fields, environment = worker_environment
    command = register_pdf(indexer)
    document_id = command.document_id
    message = command.model_dump(mode="json")
    with pika.BlockingConnection(fields) as connection:
        channel = connection.channel()
        channel.queue_declare(QUEUE, durable=True, arguments={
            "x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
        })
        channel.queue_purge(QUEUE)
        channel.confirm_delivery()
        send(channel, message)
        original = original_path(document_id)
        marker = tmp_path / "processing"
        with child_worker(environment | {"TEST_PROCESSING_MARKER": str(marker)}, tmp_path) as first:
            wait_for(lambda: marker.is_file(), first)
            time.sleep(6)
            assert queue_depth(channel) == 0

        with child_worker(environment, tmp_path) as resumed:
            wait_for(lambda: document_status(indexer, document_id) == "ready" and original.is_file(), resumed)
            send(channel, message)
            send(channel, message)
            with indexer.sessions.begin() as session:
                session.get(Document, document_id).status = "deleting"
            deletion = message | {"message_type": "delete_document", "message_id": str(uuid4()), "file_path": None}
            send(channel, deletion)
            send(channel, deletion)
            wait_for(lambda: document_status(indexer, document_id) is None and not original.exists(), resumed)
            wait_for(lambda: queue_depth(channel) == 0, resumed)
        with indexer.sessions() as session:
            assert session.scalar(select(func.count(Chunk.id))) == 0


def test_worker_waits_for_processing_before_reconnecting(worker_environment, indexer, tmp_path):
    # Arrange
    fields, environment = worker_environment
    command = register_pdf(indexer)
    with pika.BlockingConnection(fields) as connection:
        channel = connection.channel()
        channel.queue_declare(QUEUE, durable=True, arguments={
            "x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
        })
        channel.queue_purge(QUEUE)

        # Act
        send(channel, command.model_dump(mode="json"))
        with child_worker(environment | {"TEST_RECONNECT_DIR": str(tmp_path)}, tmp_path) as child:
            wait_for(lambda: (tmp_path / "reconnected").exists(), child)
            wait_for(lambda: queue_depth(channel) == 0, child)

        # Assert
        assert not (tmp_path / "reconnected_early").exists()
        assert document_status(indexer, command.document_id) == "ready"


def test_backend_outbox_transactions_and_recovery(initialized_database, tmp_path):
    url = os.getenv("TEST_RABBITMQ_URL")
    if not url:
        pytest.skip("Set TEST_RABBITMQ_URL for RabbitMQ integration tests.")
    with pika.BlockingConnection(pika.URLParameters(url)) as connection:
        channel = connection.channel()
        channel.queue_declare(QUEUE, durable=True, arguments={
            "x-single-active-consumer": True, "x-consumer-timeout": DELIVERY_TIMEOUT_MS,
        })
        channel.queue_purge(QUEUE)
    _, schema = initialized_database
    environment = {**os.environ, "TEST_KB_SCHEMA": schema, "TEST_KB_FILES": str(tmp_path)}
    project = Path(__file__).resolve().parents[3] / "tests" / "DocumentProcessing" / "DocumentProcessing.csproj"
    subprocess.run(["dotnet", "run", "--project", str(project), "-p:NuGetAudit=false"],
                   env=environment, timeout=120, check=True)


def send(channel, message):
    channel.basic_publish("", QUEUE, json.dumps(message).encode(), mandatory=True,
                          properties=pika.BasicProperties(delivery_mode=2))


def queue_depth(channel):
    return channel.queue_declare(QUEUE, passive=True).method.message_count


def document_status(indexer, document_id):
    with indexer.sessions() as session:
        return session.scalar(select(Document.status).where(Document.id == document_id))


def wait_for(predicate, child):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        assert child.poll() is None, "Worker exited before completing the command"
        if predicate():
            return
        time.sleep(0.1)
    pytest.fail("Worker did not reach the expected state")


@contextmanager
def child_worker(environment, tmp_path):
    with (tmp_path / "worker.log").open("a", encoding="utf-8") as log:
        child = subprocess.Popen([sys.executable, "-c", WORKER_SCRIPT], env=environment, stdout=log, stderr=log)
        try:
            yield child
        except Exception:
            print((tmp_path / "worker.log").read_text(encoding="utf-8", errors="replace"))
            raise
        finally:
            child.kill()
            child.wait(timeout=10)
