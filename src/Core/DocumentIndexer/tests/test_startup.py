from dataclasses import dataclass
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call

import httpx
import main as worker
import pytest


@dataclass
class Startup:
    ready_file: Path
    engine: Mock
    initialize_schema: Mock
    run_worker: AsyncMock


@pytest.fixture
def startup(monkeypatch, tmp_path):
    ready_file = tmp_path / "schema-ready"
    monkeypatch.setenv("INDEXER_SCHEMA_READY_FILE", str(ready_file))
    monkeypatch.setenv("EMBEDDINGS_URL", "http://embeddings.test")
    startup = Startup(ready_file, Mock(), Mock(), AsyncMock())
    monkeypatch.setattr(worker, "create_db_engine", lambda: startup.engine)
    monkeypatch.setattr(worker, "initialize_schema", startup.initialize_schema)
    monkeypatch.setattr(worker, "run_worker", startup.run_worker)
    return startup


@pytest.mark.asyncio
async def test_schema_is_ready_while_embeddings_start_and_worker_waits(startup, monkeypatch):
    async def check_readiness(options):
        startup.initialize_schema.assert_called_once_with(startup.engine)
        assert startup.ready_file.is_file()
        startup.run_worker.assert_not_awaited()

    monkeypatch.setattr(worker, "wait_for_embeddings", check_readiness)

    await worker.main()

    startup.run_worker.assert_awaited_once()
    startup.engine.dispose.assert_called_once()
    assert not startup.ready_file.exists()


@pytest.mark.asyncio
async def test_schema_failure_prevents_readiness_and_consumption(startup):
    startup.initialize_schema.side_effect = RuntimeError("database unavailable")

    with pytest.raises(RuntimeError, match="database unavailable"):
        await worker.main()

    assert not startup.ready_file.exists()
    startup.run_worker.assert_not_awaited()
    startup.engine.dispose.assert_called_once()


@pytest.mark.asyncio
async def test_wait_for_embeddings_retries_connection_and_http_errors(monkeypatch):
    request = httpx.Request("GET", "http://embeddings.test/health")
    get = AsyncMock(side_effect=[
        httpx.ConnectError("starting"),
        httpx.Response(503, request=request),
        httpx.Response(200, request=request),
    ])
    sleep = AsyncMock()
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(worker.asyncio, "sleep", sleep)

    monkeypatch.setenv("EMBEDDINGS_URL", "http://embeddings.test")
    await worker.wait_for_embeddings(worker.EmbeddingsOptions.from_environment())

    assert get.await_args_list == [call("/health")] * 3
    assert sleep.await_count == 2
