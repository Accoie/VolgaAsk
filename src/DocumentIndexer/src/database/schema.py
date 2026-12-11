from sqlalchemy import Engine

import storage
from database.models import Base

def initialize_schema(engine: Engine) -> None:
    """Готовит каталоги хранения и создаёт отсутствующие таблицы."""
    (storage.KB_ROOT / "raw").mkdir(parents=True, exist_ok=True)
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        Base.metadata.create_all(connection)
