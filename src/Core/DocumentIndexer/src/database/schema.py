from sqlalchemy import Engine

from database.models import Base


def initialize_schema(engine: Engine) -> None:
    """Создаёт отсутствующие таблицы и подключает pgvector."""
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        Base.metadata.create_all(connection)
