import os
from uuid import uuid4

import pytest
from knowledge_database import create_db_engine
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import storage
from database.schema import initialize_schema
from indexer import DocumentIndexer


@pytest.fixture
def database(tmp_path, monkeypatch):
    database_url = os.getenv("TEST_KB_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_KB_DATABASE_URL for PostgreSQL integration tests.")
    schema = f"processing_test_{uuid4().hex}"
    admin = create_db_engine(database_url)
    with admin.begin() as connection:
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    engine = create_engine(
        database_url,
        connect_args={"options": f"-c search_path={schema},public"},
        execution_options={"schema_translate_map": {None: schema}},
    )
    monkeypatch.setattr(storage, "KB_ROOT", tmp_path)
    (tmp_path / "raw").mkdir()
    try:
        yield engine, schema
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()


@pytest.fixture
def initialized_database(database):
    initialize_schema(database[0])
    return database


@pytest.fixture
def indexer(initialized_database):
    return DocumentIndexer(sessionmaker(initialized_database[0]))
