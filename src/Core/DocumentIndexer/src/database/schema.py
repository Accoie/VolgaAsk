from sqlalchemy import Engine

from database.models import Base
from database.rename_tables import rename_knowledge_tables


def initialize_schema(engine: Engine) -> None:
    """Создаёт отсутствующие таблицы и подключает pgvector."""
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        rename_knowledge_tables(connection)
        Base.metadata.create_all(connection)
