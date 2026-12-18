import os
from uuid import uuid4

import pytest
from knowledge_database import create_db_engine
from sqlalchemy import text

from database.search import PostgresSearch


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
            connection.exec_driver_sql("CREATE TEMP TABLE kb_documents (id uuid, status text) ON COMMIT PRESERVE ROWS")
            connection.exec_driver_sql("""
                CREATE TEMP TABLE chunks (
                    id integer, document_id text, document_date text, chunk_index integer, amendant boolean,
                    headings varchar[], page_numbers integer[], text text, embedding vector(768)
                ) ON COMMIT PRESERVE ROWS
                """)
            connection.execute(text("INSERT INTO kb_documents VALUES (:deleting, 'deleting'), (:visible, 'ready')"),
                               {"deleting": deleting, "visible": visible})
            statement = text("""
                INSERT INTO chunks VALUES (:id, :document, '2026-01-01', 0, false, '{}', '{}',
                    'Справка об обучении', CAST(:vector AS vector))
                """)
            connection.execute(statement, [
                {"id": 1, "document": str(deleting), "vector": str(vector)},
                {"id": 2, "document": str(visible), "vector": str(vector)},
            ])
        search = PostgresSearch(engine)

        # Act
        neighbors = search.nearest(vector, 5)
        excerpts = search.recent_excerpts("справка", set(), 5)

        # Assert
        assert [chunk.document_id for chunk in neighbors] == [str(visible)]
        assert [chunk.document_id for chunk in excerpts] == [str(visible)]
    finally:
        engine.dispose()
