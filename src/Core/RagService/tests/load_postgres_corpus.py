"""Загрузка снимка в пустую тестовую БД из контейнера DocumentIndexer."""

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, UUID, uuid5

from corpus_snapshot import AMENDMENT, STATUTE, SnapshotDocument, read_snapshot
from postgres_corpus import open_test_database
from sqlalchemy import select
from sqlalchemy.orm import Session

# Скрипт запускается в DocumentIndexer, где database.models содержит модели записи.
if TYPE_CHECKING:
    from DocumentIndexer.src.database.models import Base, Chunk, Document, DocumentAmendment
else:
    from database.models import Base, Chunk, Document, DocumentAmendment


def add_document(db: Session, filename: str, snapshot: SnapshotDocument) -> UUID:
    checksum = snapshot["sha256"]
    document_id = uuid5(NAMESPACE_URL, checksum)
    rows = snapshot["chunks"]
    stamp = rows[0]["document_date"]
    document = Document(
        id=document_id,
        filename=filename,
        title=Path(filename).stem,
        checksum=checksum,
        status="ready",
        document_date=date.fromisoformat(stamp) if stamp else None,
    )
    db.add(document)
    db.flush()
    db.add_all(Chunk(document_id=str(document_id), **row) for row in rows)
    db.flush()
    return document_id


def load_corpus(db: Session) -> None:
    if db.scalar(select(Document.id).limit(1)) or db.scalar(select(Chunk.id).limit(1)):
        raise ValueError("В тестовой базе уже есть данные.")

    documents = read_snapshot()
    ids = {name: add_document(db, name, document) for name, document in documents.items()}
    db.add(DocumentAmendment(document_id=ids[AMENDMENT], target_document_id=ids[STATUTE]))


def main() -> None:
    with open_test_database() as engine, engine.begin() as connection:
        Base.metadata.create_all(connection)
        with Session(connection) as db, db.begin():
            load_corpus(db)


if __name__ == "__main__":
    main()
