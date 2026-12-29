import os
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from database.knowledge_models import KnowledgeDocument
from database.models import Chunk
from database.search import PostgresKnowledgeSearchRepository
from llm.embeddings import EMBEDDING_DIMENSIONS
from postgres_corpus import open_test_database
from sqlalchemy import insert, update
from sqlalchemy.engine import Connection, Engine

QUERY_VECTOR = [1.0] * EMBEDDING_DIMENSIONS


@pytest.fixture
def search_database() -> Iterator[Engine]:
    if not os.getenv("TEST_KB_DATABASE_URL"):
        pytest.skip("Set TEST_KB_DATABASE_URL for PostgreSQL integration tests.")
    with open_test_database() as engine:
        with engine.begin() as connection:
            create_temporary_tables(connection)
        yield engine.execution_options(schema_translate_map={None: "pg_temp"})


def create_temporary_tables(connection: Connection) -> None:
    connection.exec_driver_sql("""
        CREATE TEMP TABLE kb_document (
            id uuid PRIMARY KEY, status text, title text, checksum text,
            document_date date, effective_date date
        )
    """)
    connection.exec_driver_sql("CREATE TEMP TABLE kb_document_relation (document_id uuid, target_document_id uuid)")
    connection.exec_driver_sql("""
        CREATE TEMP TABLE kb_document_chunk (
            id integer, document_id text, document_date text, chunk_index integer, amendant boolean,
            headings varchar[], page_numbers integer[], text text, embedding vector
        )
    """)


def seed_documents(connection: Connection) -> UUID:
    deleting, visible, missing = uuid4(), uuid4(), uuid4()
    connection.execute(
        insert(KnowledgeDocument),
        [
            {"id": deleting, "status": "deleting", "title": "Справка", "checksum": "v2"},
            {"id": visible, "status": "ready", "title": "Справка", "checksum": "v1"},
        ],
    )
    chunks = [
        {
            "id": index,
            "document_id": str(document_id),
            "chunk_index": 0,
            "document_date": "2026-01-01",
            "text": "Справка об обучении",
            "embedding": QUERY_VECTOR,
        }
        for index, document_id in enumerate((deleting, visible, missing), 1)
    ]
    connection.execute(insert(Chunk), chunks)
    return visible


def test_search_hides_deleting_documents_before_index_cleanup(search_database: Engine):
    with search_database.begin() as connection:
        visible = seed_documents(connection)
    search = PostgresKnowledgeSearchRepository(search_database)

    neighbors = search.find_nearest_chunks(QUERY_VECTOR, 5)
    excerpts = search.find_recent_excerpts("справка", set(), 5)
    assert [chunk.document_id for chunk in neighbors] == [str(visible)]
    assert [chunk.document_id for chunk in excerpts] == [str(visible)]

    assert str(visible) in search.get_document_sources([str(visible)])
    with search_database.begin() as connection:
        mark_deleting = update(KnowledgeDocument).where(KnowledgeDocument.id == visible).values(status="deleting")
        connection.execute(mark_deleting)
    assert not search.get_document_sources([str(visible)])
