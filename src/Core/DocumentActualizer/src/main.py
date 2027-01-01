from threading import Event, Lock, Thread
from time import monotonic

import requests
from catalog_database import CatalogDocument, record_sync_outcome
from catalog_update import list_imported_documents, record_version, update_catalog
from portal import PAGE, fetch_portal_pdf, parse_document_listing
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from volgaask_logging import get_logger

logger = get_logger(__name__)

LISTING_INTERVAL_SECONDS = 300
PDF_INTERVAL_SECONDS = 3600
REFRESH_COOLDOWN_SECONDS = 15
PORTAL_TIMEOUT_SECONDS = 30


class CatalogMonitor:
    """Объединяет ручные и плановые проверки в одном процессе актуализатора."""

    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions
        self.stop = Event()
        self._lock = Lock()
        self._next_request = 0.0
        self._listing_ok = False
        self._pdf_warning = None

    def refresh_listing(self) -> bool:
        with self._lock:
            if monotonic() < self._next_request:
                return self._listing_ok
            try:
                sync_portal_catalog(self.sessions)
            except (ValueError, requests.RequestException):
                logger.exception("Ошибка обновления каталога")
                self._listing_ok = False
            else:
                self._listing_ok = True
            self._save_status(refreshed=self._listing_ok)
            self._next_request = monotonic() + REFRESH_COOLDOWN_SECONDS
            return self._listing_ok

    def _save_status(self, *, refreshed: bool) -> None:
        error = self._pdf_warning if self._listing_ok else "Портал временно недоступен"
        with self.sessions.begin() as db:
            record_sync_outcome(db, error, refreshed=refreshed)

    def run(self) -> None:
        worker = Thread(target=self._monitor_versions, daemon=True)
        while not self.stop.is_set():
            try:
                if self.refresh_listing() and worker.ident is None:
                    worker.start()
            except SQLAlchemyError:
                logger.exception("Не удалось обновить каталог в базе")
            self.stop.wait(LISTING_INTERVAL_SECONDS)

    def _monitor_versions(self) -> None:
        while not self.stop.is_set():
            try:
                warning = check_imported_versions(self.sessions)
                with self._lock:
                    self._pdf_warning = warning
                    self._save_status(refreshed=False)
            except SQLAlchemyError:
                logger.exception("Не удалось сверить версии PDF")
            self.stop.wait(PDF_INTERVAL_SECONDS)


def sync_portal_catalog(sessions: sessionmaker[Session]) -> None:
    """Сверяет каталог с доступными документами портала."""
    page = requests.get(PAGE, timeout=PORTAL_TIMEOUT_SECONDS)
    page.raise_for_status()
    portal_entries = parse_document_listing(page.content)
    if not portal_entries:
        raise ValueError("На странице не найдено документов")

    with sessions.begin() as db:
        update_catalog(db, portal_entries)


def check_imported_versions(sessions: sessionmaker[Session]) -> str | None:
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
        logger.exception("Не удалось проверить PDF: %s", entry.url)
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
        logger.info("Повторная проверка PDF после тайм-аута: %s", url)
        return fetch_portal_pdf(url, previous=previous)
