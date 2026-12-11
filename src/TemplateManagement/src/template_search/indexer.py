from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..models import Base, Form
from .embeddings import EMBEDDING_DIMENSIONS, TITLE_PROMPT, embedding_model


class TemplateTitleEmbedding(Base):
    """Хранит вектор и название шаблона, по которому он построен."""

    __tablename__ = "form_template_embeddings"
    template_id: Mapped[str] = mapped_column(ForeignKey(Form.id, ondelete="CASCADE"), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))


class TemplateIndexer:
    def index_template_title(self, db: Session, template_id: str, title: str) -> None:
        """Обновляет вектор в транзакции публикации, если название изменилось."""
        indexed_title = db.get(TemplateTitleEmbedding, template_id)
        if indexed_title is not None and indexed_title.title == title:
            return

        embedding = embedding_model().encode(title, prompt_name=TITLE_PROMPT).tolist()
        if indexed_title is None:
            db.add(TemplateTitleEmbedding(template_id=template_id, title=title, embedding=embedding))
            return

        indexed_title.title = title
        indexed_title.embedding = embedding
