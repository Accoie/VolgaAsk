from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

CONNECT_TIMEOUT_SECONDS = 5


class DatabaseOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DATABASE_", frozen=True, hide_input_in_errors=True)

    url: SecretStr


def create_db_engine(url: str | None = None) -> Engine:
    database_url = url or DatabaseOptions().url.get_secret_value()
    if not database_url:
        raise RuntimeError("Укажите адрес для подключения к базе знаний.")
    return create_engine(
        database_url,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,
    )
