from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..models import Base, Form, sessions
from llm.embeddings import EMBEDDING_DIMENSIONS, Embedder


class TemplateTitleEmbedding(Base):
    """Хранит вектор и название шаблона, по которому он построен."""

    __tablename__ = "form_template_embeddings"
    template_id: Mapped[str] = mapped_column(ForeignKey(Form.id, ondelete="CASCADE"), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))


class TemplateIndexer:
    @staticmethod
    def prepare_embedding(template_id: str, title: str) -> list[float] | None:
        query = select(TemplateTitleEmbedding.title).where(TemplateTitleEmbedding.template_id == template_id)
        with sessions()() as db:
            indexed_title = db.scalar(query)
        if indexed_title == title:
            return None
        return Embedder().embed_batch([title])[0]

    @staticmethod
    def store_embedding(db: Session, template_id: str, title: str, vector: list[float] | None) -> None:
        if vector is None:
            return
        db.merge(TemplateTitleEmbedding(template_id=template_id, title=title, embedding=vector))
