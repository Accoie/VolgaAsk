"""Согласует сохранение файлов бланков с удалением бесхозных копий."""
import asyncio
from datetime import timedelta
from itertools import islice
from time import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from volgaask_logging import get_logger

from . import template_file_storage
from .models import Form, FormVersion, sessions

STORAGE_LOCK_ID = 384712983
CLEANUP_INTERVAL = timedelta(hours=1)
ORPHAN_RETENTION = timedelta(days=1)
BATCH_SIZE = 200
logger = get_logger(__name__)


def save_template_file(db: Session, content: bytes) -> str:
    """До конца транзакции запрещает очистку, включая повторное использование файла."""
    db.execute(select(func.pg_advisory_xact_lock_shared(STORAGE_LOCK_ID)))
    return template_file_storage.save_file(content)


async def maintain_storage(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(remove_orphans)
        except Exception:
            logger.exception("Не удалось очистить хранилище шаблонов")
        try:
            await asyncio.wait_for(stop.wait(), timeout=CLEANUP_INTERVAL.total_seconds())
        except TimeoutError:
            continue


def remove_orphans() -> None:
    cutoff = time() - ORPHAN_RETENTION.total_seconds()
    candidates = template_file_storage.old_file_keys(cutoff)
    while batch := list(islice(candidates, BATCH_SIZE)):
        with sessions().begin() as db:
            if not db.scalar(select(func.pg_try_advisory_xact_lock(STORAGE_LOCK_ID))):
                continue
            unused = set(batch) - referenced_keys(db, batch)
            for key in unused:
                remove_old_file(key, cutoff)


def referenced_keys(db: Session, keys: list[str]) -> set[str]:
    """Учитывает оригиналы, черновики, все опубликованные и архивные версии."""
    originals = select(Form.file_key).where(Form.file_key.in_(keys))
    versions = select(FormVersion.file_key).where(FormVersion.file_key.in_(keys))
    return set(db.scalars(originals.union(versions)))


def remove_old_file(key: str, cutoff: float) -> None:
    path = template_file_storage.file_path(key)
    try:
        if template_file_storage.is_old_file(path, cutoff):
            path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Удаление файла шаблона %s отложено", key, exc_info=True)
