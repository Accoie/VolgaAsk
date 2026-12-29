"""Подключение только к выделенной базе эксперимента."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from knowledge_database import create_db_engine
from sqlalchemy import func, select
from sqlalchemy.engine import Engine


@contextmanager
def open_test_database() -> Iterator[Engine]:
    engine = create_db_engine(os.environ["TEST_KB_DATABASE_URL"])
    try:
        with engine.connect() as connection:
            if connection.scalar(select(func.current_database())) != "rag_service_test":
                raise ValueError("Требуется отдельная база rag_service_test.")
        yield engine
    finally:
        engine.dispose()
