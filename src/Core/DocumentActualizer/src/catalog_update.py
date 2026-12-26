from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from catalog_database import CatalogDocument, LibraryDocument


def update_catalog(db: Session, entries: dict[str, tuple[str, str]]) -> None:
    """Синхронизирует ссылки из HTML, не меняя сведения о содержимом файлов."""
    existing = {row.url: row for row in db.scalars(select(CatalogDocument))}
    for url, (title, filename) in entries.items():
        document = existing.pop(url, None)
        if document is None:
            document = CatalogDocument(id=uuid4(), url=url)
            db.add(document)
        document.title = title
        document.filename = filename
        document.available = True
    for missing in existing.values():
        missing.available = False


def list_imported_documents(db: Session) -> list[CatalogDocument]:
    imported = select(LibraryDocument.catalog_document_id).where(LibraryDocument.status == "ready")
    query = select(CatalogDocument).where(CatalogDocument.available, CatalogDocument.id.in_(imported))
    return list(db.scalars(query))


def record_version(db: Session, entry: CatalogDocument, checksum: str, etag: str | None) -> bool:
    """Не перезаписывает результат параллельной проверки или импорта."""
    query = update(CatalogDocument).where(
        CatalogDocument.id == entry.id,
        CatalogDocument.available,
        CatalogDocument.checksum == entry.checksum,
        CatalogDocument.etag == entry.etag,
    ).values(checksum=checksum, etag=etag).returning(CatalogDocument.id)
    return db.scalar(query) is not None
