import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

CONNECT_TIMEOUT_SECONDS = 5


def create_db_engine(url: str | None = None) -> Engine:
    database_url = url or os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Укажите DATABASE_URL для подключения к базе знаний.")
    return create_engine(
        database_url,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,
    )
