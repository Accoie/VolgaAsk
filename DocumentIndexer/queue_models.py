from datetime import date, datetime
from uuid import UUID

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class QueueBase(DeclarativeBase):
    pass


class Document(QueueBase):
    """Документ в очереди индексации."""

    __tablename__ = "kb_documents"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    status: Mapped[str]
    created_at: Mapped[datetime]
    checksum: Mapped[str]
    catalog_id: Mapped[UUID | None]
    source: Mapped[str | None]
    document_date: Mapped[date | None]
    payload: Mapped[bytes | None]
    ocr_applied: Mapped[bool]
    error_code: Mapped[str | None]


class CatalogEntry(QueueBase):
    """Источник PDF в каталоге портала."""

    __tablename__ = "kb_catalog"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    url: Mapped[str]
    checksum: Mapped[str | None]
    available: Mapped[bool]
