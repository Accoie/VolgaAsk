from datetime import date, datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import ARRAY, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CatalogDocument(Base):
    __tablename__ = "kb_catalog_document"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    url: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str | None] = mapped_column(Text)
    etag: Mapped[str | None] = mapped_column(Text)
    available: Mapped[bool] = mapped_column(server_default=text("true"))


class Document(Base):
    __tablename__ = "kb_document"
    __table_args__ = (
        CheckConstraint("status IN ('queued','indexing','ready','failed','deleting')", name="kb_document_status_check"),
        Index("kb_document_catalog_document_id", "catalog_document_id"),
        Index("kb_active_checksum", "checksum", unique=True, postgresql_where=text("status <> 'failed'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ocr_applied: Mapped[bool] = mapped_column(server_default=text("false"))
    document_date: Mapped[date | None]
    effective_date: Mapped[date | None]
    catalog_document_id: Mapped[UUID | None] = mapped_column(ForeignKey("kb_catalog_document.id"))


class DocumentUpdate(Base):
    """Связывает новую редакцию с оригиналом только на время индексации."""

    __tablename__ = "kb_document_update"

    document_id: Mapped[UUID] = mapped_column(ForeignKey("kb_document.id", ondelete="CASCADE"), primary_key=True)
    previous_id: Mapped[UUID] = mapped_column(ForeignKey("kb_document.id"), unique=True)


class DocumentAmendment(Base):
    __tablename__ = "kb_document_relation"
    __table_args__ = (
        CheckConstraint("document_id <> target_document_id", name="kb_document_relation_check"),
        Index("kb_document_relation_target", "target_document_id"),
    )

    document_id: Mapped[UUID] = mapped_column(ForeignKey("kb_document.id", ondelete="CASCADE"), primary_key=True)
    target_document_id: Mapped[UUID] = mapped_column(ForeignKey("kb_document.id", ondelete="CASCADE"), primary_key=True)


class CatalogSync(Base):
    __tablename__ = "kb_catalog_sync"

    id: Mapped[bool] = mapped_column(primary_key=True, server_default=text("true"))
    refreshed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class Chunk(Base):
    __tablename__ = "kb_document_chunk"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(String(255), index=True)
    document_date: Mapped[str | None] = mapped_column(String(10))
    chunk_index: Mapped[int]
    amendant: Mapped[bool] = mapped_column(default=False, index=True)
    headings: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    page_numbers: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(768))


class OutboxMessage(Base):
    __tablename__ = "kb_outbox_message"
    __table_args__ = (
        CheckConstraint("message_type IN ('index_document','delete_document')", name="kb_outbox_message_type_check"),
        Index("kb_outbox_pending", "created_at", "message_id", postgresql_where=text("published_at IS NULL")),
        Index("kb_outbox_published", "published_at", postgresql_where=text("published_at IS NOT NULL")),
    )

    message_id: Mapped[UUID] = mapped_column(primary_key=True)
    message_type: Mapped[str] = mapped_column(Text)
    document_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
