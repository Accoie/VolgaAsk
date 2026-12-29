from datetime import datetime
from functools import cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict
from sqlalchemy import (
    DDL,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from volgaask_settings import EnvironmentOptions

CATALOG_SCHEMA_LOCK = 384712981


def initialize_catalog() -> None:
    """Подготавливает схему каталога перед запуском сервиса."""
    # Регистрирует таблицу векторов в Base.metadata до создания каталога.
    from .template_search import indexer  # noqa: F401

    with sessions().begin() as db:
        db.execute(select(func.pg_advisory_xact_lock(CATALOG_SCHEMA_LOCK)))
        db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(db.connection())


@cache
def sessions():
    """Подключает сервис к каталогу шаблонов."""
    url = make_url(TemplateDatabaseOptions.from_environment().dsn.get_secret_value()).set(
        drivername="postgresql+psycopg"
    )
    return sessionmaker(create_engine(url, pool_pre_ping=True))


class TemplateDatabaseOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="TEMPLATE_", frozen=True, hide_input_in_errors=True)

    dsn: SecretStr


class Base(DeclarativeBase):
    pass


class Form(Base):
    """Исходный бланк и номер текущей редакции."""

    __tablename__ = "form_templates"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    source_url: Mapped[str | None] = mapped_column(Text, unique=True)
    filename: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    protected_fields: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    revision: Mapped[int] = mapped_column(server_default=text("0"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FormVersion(Base):
    """Содержимое конкретной редакции."""

    __tablename__ = "form_versions"
    template_id: Mapped[str] = mapped_column(ForeignKey(Form.id), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)


class ProfileSource(Base):
    """Доступное поле профиля без персональных данных."""

    __tablename__ = "form_profile_sources"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)


event.listen(
    ProfileSource.__table__,
    "after_create",
    DDL(Path(__file__).with_name("profile_sources.sql").read_text(encoding="utf-8")),
)


class Component(Base):
    """Общее определение поля."""

    __tablename__ = "form_components"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    profile_key: Mapped[str | None] = mapped_column(ForeignKey(ProfileSource.key))
    definition: Mapped[dict] = mapped_column(JSONB)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Binding(Base):
    """Настройки и порядок поля в опубликованной версии."""

    __tablename__ = "form_template_components"
    __table_args__ = (
        ForeignKeyConstraint(["template_id", "revision"], [FormVersion.template_id, FormVersion.revision]),
        UniqueConstraint("template_id", "revision", "position"),
    )
    template_id: Mapped[str] = mapped_column(Text, primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    component_key: Mapped[str] = mapped_column(ForeignKey(Component.key), primary_key=True)
    position: Mapped[int]
    overrides: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'"))
