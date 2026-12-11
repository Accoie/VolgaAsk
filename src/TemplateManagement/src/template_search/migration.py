from sqlalchemy import text
from sqlalchemy.orm import Session

from ..models import Base


def migrate_template_catalog(db: Session) -> None:
    """Создаёт схему каталога и подключает pgvector."""
    db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(db.connection())
