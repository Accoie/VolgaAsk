import logging
import time

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from catalog_database import CatalogDocument, create_sessions, save_sync
from portal import PAGE, fetch, listing
from reconcile import PortalPdf, reconcile

SLEEP_TIME = 3600
TIMEOUT = 30


def scan_pdf(url: str, title: str, filename: str, previous: tuple[str | None, str | None] | None) -> PortalPdf:
    """Проверяет PDF и записывает ошибку скачивания в журнал."""
    try:
        checksum, etag = fetch(url, previous=previous)
    except (requests.RequestException, ValueError):
        logging.exception("Не удалось проверить PDF: %s", url)
        checksum, etag = None, None
    return PortalPdf(title, filename, checksum, etag)


def synchronize(sessions: sessionmaker[Session]) -> str | None:
    """Обновляет каталог и проверяет каждый найденный PDF."""
    page = requests.get(PAGE, timeout=TIMEOUT)
    page.raise_for_status()
    entries = listing(page.content)
    if not entries:
        raise ValueError("На странице не найдено документов")
    with sessions() as db:
        rows = db.execute(select(CatalogDocument.url, CatalogDocument.checksum, CatalogDocument.etag)).all()
        previous = {url: (checksum, etag) for url, checksum, etag in rows}
    observed = {url: scan_pdf(url, title, filename, previous.get(url))
                for url, (title, filename) in entries.items()}
    with sessions.begin() as db:
        reconcile(db, observed)
    errors = sum(item.checksum is None for item in observed.values())
    return f"Не удалось прочитать PDF: {errors}" if errors else None


def main() -> None:
    """Периодически обновляет каталог."""
    logging.basicConfig(level=logging.INFO)
    sessions = create_sessions()
    while True:
        try:
            warning = synchronize(sessions)
        except (ValueError, requests.RequestException):
            logging.exception("Ошибка обновления каталога")
            with sessions.begin() as db:
                save_sync(db, "Портал временно недоступен", refreshed=False)
        else:
            with sessions.begin() as db:
                save_sync(db, warning, refreshed=True)
        time.sleep(SLEEP_TIME)


if __name__ == "__main__":
    main()
