import logging
from time import sleep

import requests
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from catalog_database import CatalogDocument, create_sessions, record_sync_outcome
from catalog_update import list_imported_documents, record_version, update_catalog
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

    with sessions.begin() as db:
        update_catalog(db, portal_entries)
    with sessions() as db:
        imported = list_imported_documents(db)

    failed = [entry.filename for entry in imported if not check_version(sessions, entry)]
    if not failed:
        return None
    return "Не удалось проверить обновления: " + ", ".join(failed)


def check_version(sessions: sessionmaker[Session], entry: CatalogDocument) -> bool:
    previous = entry.checksum, entry.etag
    try:
        version = fetch_with_timeout_retry(entry.url, previous)
    except (requests.RequestException, ValueError, OSError):
        logging.exception("Не удалось проверить PDF: %s", entry.url)
        return False

    if version != previous:
        with sessions.begin() as db:
            record_version(db, entry, *version)
    return True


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
