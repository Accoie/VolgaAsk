import logging
import time

import requests
from sqlalchemy.orm import Session, sessionmaker

from database import CatalogDocument, create_sessions, save_sync, update_listing
from portal import PAGE, fetch, listing


def update_pdf(sessions: sessionmaker[Session], url: str) -> bool:
    """Проверяет PDF и сохраняет контрольную сумму."""
    with sessions() as db:
        document = db.get(CatalogDocument, url)
        previous = (document.checksum, document.etag) if document else None
    try:
        checksum, etag = fetch(url, previous=previous)
    except (requests.RequestException, ValueError):
        checksum, etag = None, None
    with sessions.begin() as db:
        document = db.get(CatalogDocument, url)
        if document:
            document.checksum = checksum
            document.etag = etag
    return checksum is not None


def synchronize(sessions: sessionmaker[Session]) -> str | None:
    """Обновляет каталог и проверяет каждый найденный PDF."""
    page = requests.get(PAGE, timeout=30)
    page.raise_for_status()
    entries = listing(page.content)
    if not entries:
        raise ValueError("На странице не найдено документов")
    with sessions.begin() as db:
        update_listing(db, entries)
    errors = sum(not update_pdf(sessions, url) for url in entries)
    return f"Не удалось прочитать PDF: {errors}" if errors else None


def main() -> None:
    """Периодически обновляет каталог."""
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
        time.sleep(3600)


if __name__ == "__main__":
    main()
