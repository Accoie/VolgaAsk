import os
from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Text, create_engine, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class CatalogDocument(Base):
    __tablename__ = "kb_catalog"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    url: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str | None] = mapped_column(Text)
    etag: Mapped[str | None] = mapped_column(Text)
    available: Mapped[bool] = mapped_column(Boolean)


class CatalogSync(Base):
    __tablename__ = "kb_sync"

    id: Mapped[bool] = mapped_column(Boolean, primary_key=True)
    refreshed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


def create_sessions() -> sessionmaker[Session]:
    """Подключается к существующей базе каталога."""
    url = make_url(os.environ["KB_DSN"]).set(drivername="postgresql+psycopg")
    return sessionmaker(create_engine(url, pool_pre_ping=True))


def save_sync(db: Session, error: str | None, *, refreshed: bool) -> None:
    """Записывает результат синхронизации, сохраняя дату последнего успеха при сбое."""
    values = {"error": error, **({"refreshed": func.now()} if refreshed else {})}
    db.execute(insert(CatalogSync).values(id=True, **values).on_conflict_do_update(
        index_elements=[CatalogSync.id], set_=values,
    ))
