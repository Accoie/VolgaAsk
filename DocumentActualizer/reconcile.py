import logging
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from catalog_database import CatalogDocument

@dataclass(frozen=True)
class PortalPdf:
    title: str
    filename: str
    checksum: str | None
    etag: str | None


def match_moves(missing: list[CatalogDocument], new: dict[str, PortalPdf]) -> dict[str, CatalogDocument]:
    """Ищет однозначные совпадения по контрольной сумме."""
    old_groups: dict[str, list[CatalogDocument]] = defaultdict(list)
    new_groups: dict[str, list[str]] = defaultdict(list)
    for document in missing:
        if document.checksum is not None:
            old_groups[document.checksum].append(document)
    for url, item in new.items():
        if item.checksum is not None:
            new_groups[item.checksum].append(url)
    matches = {}
    for checksum, urls in new_groups.items():
        candidates = old_groups.get(checksum, [])
        if len(urls) == len(candidates) == 1:
            matches[urls[0]] = candidates[0]
        elif candidates:
            logging.warning("Неоднозначное совпадение PDF %s с записями %s",
                            urls, [str(document.id) for document in candidates])
    return matches


def update_document(document: CatalogDocument, url: str, item: PortalPdf) -> None:
    """Обновляет запись и сохраняет метаданные PDF при ошибке скачивания."""
    if document.url != url:
        logging.info("PDF %s переехал с %s на %s", document.id, document.url, url)
    if item.checksum and document.checksum and document.checksum != item.checksum:
        logging.info("Обновилась редакция PDF %s (%s)", document.id, url)
    document.url = url
    document.title = item.title
    document.filename = item.filename
    document.available = True
    if item.checksum is not None:
        document.checksum = item.checksum
        document.etag = item.etag


def reconcile(db: Session, observed: dict[str, PortalPdf]) -> None:
    """Сверяет снимок портала с каталогом и сохраняет стабильные ID."""
    by_url = {document.url: document for document in db.scalars(select(CatalogDocument).with_for_update())}
    missing = [doc for url, doc in by_url.items() if url not in observed]
    new = {url: item for url, item in observed.items() if url not in by_url and item.checksum is not None}
    moves = match_moves(missing, new)
    moved_ids = {doc.id for doc in moves.values()}
    for document in missing:
        if document.id not in moved_ids:
            document.available = False
    for url, item in observed.items():
        document = by_url.get(url) or moves.get(url)
        if document is not None:
            update_document(document, url, item)
        elif url in new:
            db.add(CatalogDocument(url=url, title=item.title, filename=item.filename,
                                   checksum=item.checksum, etag=item.etag, available=True))
