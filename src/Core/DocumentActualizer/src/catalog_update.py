import logging
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from catalog_database import CatalogDocument


@dataclass(frozen=True)
class PortalPdf:
    """Метаданные PDF, найденного на портале."""

    title: str
    filename: str
    checksum: str | None
    etag: str | None


def update_catalog(db: Session, observed: dict[str, PortalPdf]) -> None:
    """Сверяет снимок портала с каталогом и сохраняет стабильные ID."""
    query = select(CatalogDocument).with_for_update()
    catalog_by_url = {document.url: document for document in db.scalars(query)}
    missing_documents = [document for url, document in catalog_by_url.items() if url not in observed]
    new_pdfs = {
        url: pdf for url, pdf in observed.items()
        if url not in catalog_by_url and pdf.checksum is not None
    }
    moved_documents = match_relocated_documents(missing_documents, new_pdfs)
    moved_ids = {document.id for document in moved_documents.values()}

    for document in missing_documents:
        if document.id not in moved_ids:
            document.available = False

    for url, pdf in observed.items():
        existing_document = catalog_by_url.get(url) or moved_documents.get(url)
        if existing_document is not None:
            update_document(existing_document, url, pdf)
        elif url in new_pdfs:
            db.add(CatalogDocument(
                url=url,
                title=pdf.title,
                filename=pdf.filename,
                checksum=pdf.checksum,
                etag=pdf.etag,
                available=True,
            ))


def match_relocated_documents(missing: list[CatalogDocument], new_documents: dict[str, PortalPdf]) -> dict[str, CatalogDocument]:
    """Ищет однозначные совпадения по контрольной сумме."""
    missing_by_checksum: dict[str, list[CatalogDocument]] = defaultdict(list)
    new_urls_by_checksum: dict[str, list[str]] = defaultdict(list)
    for document in missing:
        if document.checksum is not None:
            missing_by_checksum[document.checksum].append(document)
    for url, pdf in new_documents.items():
        if pdf.checksum is not None:
            new_urls_by_checksum[pdf.checksum].append(url)

    matches = {}
    for checksum, urls in new_urls_by_checksum.items():
        candidates = missing_by_checksum.get(checksum, [])
        is_unique_match = len(urls) == len(candidates) == 1
        if is_unique_match:
            matches[urls[0]] = candidates[0]
        elif candidates:
            logging.warning(
                "Неоднозначное совпадение PDF %s с записями %s",
                urls, [str(document.id) for document in candidates],
            )

    return matches


def update_document(document: CatalogDocument, url: str, pdf: PortalPdf) -> None:
    """Обновляет запись и сохраняет метаданные PDF при ошибке скачивания."""
    if document.url != url:
        logging.info("PDF %s переехал с %s на %s", document.id, document.url, url)
    content_changed = bool(pdf.checksum and document.checksum and document.checksum != pdf.checksum)
    if content_changed:
        logging.info("Обновилась редакция PDF %s (%s)", document.id, url)

    document.url = url
    document.title = pdf.title
    document.filename = pdf.filename
    document.available = True
    if pdf.checksum is not None:
        document.checksum = pdf.checksum
        document.etag = pdf.etag
