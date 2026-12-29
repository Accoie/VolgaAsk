from database.schema import initialize_schema
from sqlalchemy import inspect


def test_upgrade_preserves_documents_relations_and_index(database):
    engine, schema = database
    with engine.begin() as db:
        db.exec_driver_sql("CREATE TABLE kb_catalog (id int PRIMARY KEY)")
        db.exec_driver_sql("CREATE TABLE kb_documents (id int PRIMARY KEY, catalog_id int REFERENCES kb_catalog)")
        db.exec_driver_sql("CREATE TABLE kb_document_relations (document_id int REFERENCES kb_documents)")
        db.exec_driver_sql("CREATE TABLE chunks (id serial PRIMARY KEY, document_id int)")
        db.exec_driver_sql("CREATE TABLE kb_document_updates (document_id int REFERENCES kb_documents)")
        db.exec_driver_sql("INSERT INTO kb_catalog VALUES (1)")
        db.exec_driver_sql("INSERT INTO kb_documents VALUES (2, 1)")
        db.exec_driver_sql("INSERT INTO kb_document_relations VALUES (2)")
        db.exec_driver_sql("INSERT INTO chunks (document_id) VALUES (2)")
        original = db.exec_driver_sql("SELECT 'chunks'::regclass::oid").scalar_one()

    initialize_schema(engine)
    initialize_schema(engine)

    with engine.connect() as db:
        assert db.exec_driver_sql("SELECT 'kb_document_chunk'::regclass::oid").scalar_one() == original
        assert (
            db.exec_driver_sql("""
            SELECT catalog.id FROM kb_catalog_document catalog
            JOIN kb_document doc ON doc.catalog_document_id = catalog.id
            JOIN kb_document_relation rel ON rel.document_id = doc.id
            JOIN kb_document_chunk part ON part.document_id = doc.id
        """).scalar_one()
            == 1
        )
        (foreign_key,) = inspect(db).get_foreign_keys("kb_document", schema=schema)
        assert foreign_key["referred_table"] == "kb_catalog_document"
        assert foreign_key["name"] == "kb_document_catalog_document_id_fkey"
