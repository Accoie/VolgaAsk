"""Переименование существующей схемы базы знаний без пересоздания индекса."""

from sqlalchemy import Connection, inspect

TABLE_NAMES = {
    "kb_catalog": "kb_catalog_document",
    "kb_documents": "kb_document",
    "kb_document_updates": "kb_document_update",
    "kb_document_relations": "kb_document_relation",
    "kb_sync": "kb_catalog_sync",
    "chunks": "kb_document_chunk",
    "kb_outbox": "kb_outbox_message",
}

INDEX_NAMES = {
    "kb_documents_catalog_id": "kb_document_catalog_document_id",
    "kb_relations_target": "kb_document_relation_target",
    "ix_chunks_amendant": "ix_kb_document_chunk_amendant",
    "ix_chunks_document_id": "ix_kb_document_chunk_document_id",
}


def rename_knowledge_tables(connection: Connection) -> None:
    schema = connection.exec_driver_sql("SELECT current_schema()").scalar_one()
    inspector = inspect(connection)
    tables = set(inspector.get_table_names(schema=schema))
    if "kb_documents" not in tables:
        return

    for old, new in TABLE_NAMES.items():
        if old in tables:
            connection.exec_driver_sql(f"ALTER TABLE {old} RENAME TO {new}")
            _rename_constraints(connection, schema, old, new)

    connection.exec_driver_sql("ALTER TABLE kb_document RENAME COLUMN catalog_id TO catalog_document_id")
    namespace = connection.dialect.identifier_preparer.quote_schema(schema)
    for old, new in INDEX_NAMES.items():
        connection.exec_driver_sql(f"ALTER INDEX IF EXISTS {namespace}.{old} RENAME TO {new}")
    connection.exec_driver_sql(f"ALTER SEQUENCE IF EXISTS {namespace}.chunks_id_seq RENAME TO kb_document_chunk_id_seq")


def _rename_constraints(connection: Connection, schema: str, old: str, new: str) -> None:
    inspector = inspect(connection)
    constraints = [
        inspector.get_pk_constraint(new, schema=schema),
        *inspector.get_foreign_keys(new, schema=schema),
        *inspector.get_unique_constraints(new, schema=schema),
        *inspector.get_check_constraints(new, schema=schema),
    ]
    quote = connection.dialect.identifier_preparer.quote
    for constraint in constraints:
        name = constraint["name"]
        if not name or not name.startswith(old + "_") or name == "kb_outbox_message_type_check":
            continue
        renamed = new + name[len(old):].replace("_catalog_id_", "_catalog_document_id_")
        connection.exec_driver_sql(f"ALTER TABLE {new} RENAME CONSTRAINT {quote(name)} TO {quote(renamed)}")
