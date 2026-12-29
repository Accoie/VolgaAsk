import asyncio
from unittest.mock import AsyncMock

import pytest
import rabbitmq
from pydantic import ValidationError


@pytest.fixture
def broker_environment(monkeypatch):
    monkeypatch.setenv("RABBITMQ__HOST", "broker")
    monkeypatch.setenv("RABBITMQ__PORT", "5673")
    monkeypatch.setenv("RABBITMQ__USER", "worker")
    monkeypatch.setenv("RABBITMQ__PASSWORD", "private-value")


def test_worker_uses_typed_connection_settings(broker_environment, monkeypatch):
    connect = AsyncMock()
    monkeypatch.setattr(rabbitmq, "connect_robust", connect)
    settings = rabbitmq.RabbitMQOptions.from_environment()

    asyncio.run(rabbitmq.connect_to_broker(settings))

    connect.assert_awaited_once()
    assert connect.await_args is not None
    arguments = connect.await_args.kwargs
    assert arguments["host"] == "broker"
    assert arguments["port"] == 5673
    assert arguments["login"] == "worker"
    assert arguments["password"] == "private-value"
    assert "private-value" not in repr(settings)


@pytest.mark.parametrize("port", ["0", "65536", "bad"])
def test_invalid_port_does_not_expose_password(broker_environment, monkeypatch, port):
    monkeypatch.setenv("RABBITMQ__PORT", port)
    with pytest.raises(ValidationError) as error:
        rabbitmq.RabbitMQOptions.from_environment()
    assert "private-value" not in str(error.value)


def test_missing_password_is_rejected(broker_environment, monkeypatch):
    monkeypatch.delenv("RABBITMQ__PASSWORD")
    with pytest.raises(ValidationError, match="password"):
        rabbitmq.RabbitMQOptions.from_environment()
