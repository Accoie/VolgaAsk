import os
from uuid import uuid4

import pytest
from knowledge_database import create_db_engine
from sqlalchemy import text

from database.search import PostgresKnowledgeSearchRepository


def test_search_hides_deleting_documents_before_index_cleanup():
    # Arrange
    database_url = os.getenv("TEST_KB_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_KB_DATABASE_URL for PostgreSQL integration tests.")
    engine = create_db_engine(database_url)
    deleting, visible = uuid4(), uuid4()
    vector = [1.0] * 768
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TEMP TABLE kb_document (id uuid PRIMARY KEY, status text, title text, checksum text, document_date date, effective_date date) ON COMMIT PRESERVE ROWS")
            connection.exec_driver_sql("CREATE TEMP TABLE kb_document_relation (document_id uuid, target_document_id uuid)")
            connection.exec_driver_sql("""
                CREATE TEMP TABLE kb_document_chunk (
                    id integer, document_id text, document_date text, chunk_index integer, amendant boolean,
                    headings varchar[], page_numbers integer[], text text, embedding vector(768)
                ) ON COMMIT PRESERVE ROWS
                """)
            connection.execute(text("INSERT INTO kb_document (id, status) VALUES (:deleting, 'deleting'), (:visible, 'ready')"),
                               {"deleting": deleting, "visible": visible})
            statement = text("""
                INSERT INTO kb_document_chunk VALUES (:id, :document, '2026-01-01', 0, false, '{}', '{}',
                    'Справка об обучении', CAST(:vector AS vector))
                """)
            connection.execute(statement, [
                {"id": 1, "document": str(deleting), "vector": str(vector)},
                {"id": 2, "document": str(visible), "vector": str(vector)},
                {"id": 3, "document": str(uuid4()), "vector": str(vector)},
            ])
        search = PostgresKnowledgeSearchRepository(engine)

        # Act
        neighbors = search.find_nearest_chunks(vector, 5)
        excerpts = search.find_recent_excerpts("справка", set(), 5)

        with engine.begin() as connection:
            connection.execute(text("UPDATE kb_document SET status='deleting' WHERE id=:visible"), {"visible": visible})
        sources = search.get_document_sources([str(visible)])

        # Assert
        assert not sources
        assert [chunk.document_id for chunk in neighbors] == [str(visible)]
        assert [chunk.document_id for chunk in excerpts] == [str(visible)]
    finally:
        engine.dispose()
