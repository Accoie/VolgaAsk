from datetime import date
from uuid import UUID

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class KnowledgeBase(DeclarativeBase):
    """Модели чтения таблиц, которыми управляет DocumentIndexer."""


class KnowledgeDocument(KnowledgeBase):
    __tablename__ = "kb_documents"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str]
    checksum: Mapped[str]
    document_date: Mapped[date | None]
    effective_date: Mapped[date | None]
    status: Mapped[str]


class DocumentAmendment(KnowledgeBase):
    __tablename__ = "kb_document_relations"

    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    target_document_id: Mapped[UUID] = mapped_column(primary_key=True)
