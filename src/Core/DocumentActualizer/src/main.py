import logging
from time import sleep

import requests
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from catalog_database import CatalogDocument, create_sessions, record_sync_outcome
from catalog_update import PortalPdf, update_catalog
from portal import PAGE, fetch_portal_pdf, parse_document_listing


SYNC_INTERVAL_SECONDS = 3600
PORTAL_TIMEOUT_SECONDS = 30


def main() -> None:
    """Периодически обновляет каталог."""
    logging.basicConfig(level=logging.INFO)
    sessions = create_sessions()
    while True:
        try:
            refresh_catalog(sessions)
        except SQLAlchemyError:
            logging.exception("Не удалось обновить каталог PDF в базе")
        sleep(SYNC_INTERVAL_SECONDS)


def refresh_catalog(sessions: sessionmaker[Session]) -> None:
    """Обновляет каталог и записывает результат попытки."""
    try:
        warning = sync_portal_catalog(sessions)
    except (ValueError, requests.RequestException):
        logging.exception("Ошибка обновления каталога")
        with sessions.begin() as db:
            record_sync_outcome(db, "Портал временно недоступен", refreshed=False)
    else:
        with sessions.begin() as db:
            record_sync_outcome(db, warning, refreshed=True)


def sync_portal_catalog(sessions: sessionmaker[Session]) -> str | None:
    """Сверяет каталог с доступными документами портала."""
    page = requests.get(PAGE, timeout=PORTAL_TIMEOUT_SECONDS)
    page.raise_for_status()
    portal_entries = parse_document_listing(page.content)
    if not portal_entries:
        raise ValueError("На странице не найдено документов")

    previous_versions = load_previous_versions(sessions)
    scanned_documents = {}
    for url, (title, filename) in portal_entries.items():
        scanned_documents[url] = inspect_portal_pdf(url, title, filename, previous_versions.get(url))

    with sessions.begin() as db:
        update_catalog(db, scanned_documents)

    failed = [pdf.filename for pdf in scanned_documents.values() if pdf.checksum is None]
    if not failed:
        return None
    return "При последней синхронизации не удалось проверить PDF на портале: " + ", ".join(failed)


def load_previous_versions(sessions: sessionmaker[Session]) -> dict[str, tuple[str | None, str | None]]:
    """Читает сохранённые контрольные суммы и ETag по URL."""
    query = select(CatalogDocument.url, CatalogDocument.checksum, CatalogDocument.etag)
    with sessions() as db:
        return {url: (checksum, etag) for url, checksum, etag in db.execute(query)}


def inspect_portal_pdf(
    url: str, title: str, filename: str, previous: tuple[str | None, str | None] | None,
) -> PortalPdf:
    """Проверяет PDF и записывает ошибку скачивания в журнал."""
    try:
        checksum, etag = fetch_with_timeout_retry(url, previous)
    except (requests.RequestException, ValueError, OSError):
        logging.exception("Не удалось проверить PDF: %s", url)
        checksum, etag = None, None

    return PortalPdf(title, filename, checksum, etag)


def fetch_with_timeout_retry(
    url: str, previous: tuple[str | None, str | None] | None,
) -> tuple[str, str | None]:
    """При временном тайм-ауте повторяет проверку один раз."""
    try:
        return fetch_portal_pdf(url, previous=previous)
    except requests.Timeout:
        logging.info("Повторная проверка PDF после тайм-аута: %s", url)
        return fetch_portal_pdf(url, previous=previous)


if __name__ == "__main__":
    main()
