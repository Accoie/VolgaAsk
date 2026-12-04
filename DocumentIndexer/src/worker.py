import logging
import os
import sys
from pathlib import Path
from uuid import UUID

import psycopg
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, load_only, sessionmaker

from chunk_model import Chunk
from db import DEFAULT_KB_DSN, create_db_engine
from indexer import Indexer
from pipeline import DocumentFailure, index_chunks, prepare_pdf
from portal import fetch_pdf
from queue_models import CatalogEntry, Document
from settings import ROOT as PROJECT_ROOT

ROOT = Path(os.getenv("KB_ROOT", PROJECT_ROOT.parent / "storage" / "kb"))
KB_DSN = os.getenv("KB_DSN", DEFAULT_KB_DSN)
ENGINE = create_db_engine()
SESSIONS = sessionmaker(ENGINE)


def initialize() -> None:
    """Готовит хранилище, индекс и очередь."""
    for name in ("staging", "raw"):
        (ROOT / name).mkdir(parents=True, exist_ok=True)
    Indexer(ENGINE).ensure_schema()
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with ENGINE.begin() as connection:
        connection.exec_driver_sql(schema)


def listen() -> None:
    """Получает уведомления и подбирает задания после перезапуска."""
    with psycopg.connect(KB_DSN, autocommit=True) as listener:
        listener.execute("LISTEN kb_changes")
        while True:
            if not process_one():
                for _ in listener.notifies(timeout=5, stop_after=1):
                    break


def process_one() -> bool:
    """Выполняет одно задание под блокировкой строки."""
    document_id = claim_job()
    if document_id is None:
        return False

    with SESSIONS.begin() as db:
        query = select(Document).where(
            Document.id == document_id, Document.status.in_(("indexing", "deleting"))
        ).with_for_update(skip_locked=True)
        document = db.scalar(query)
        if document is None:
            return False

        raw_path = ROOT / "raw" / f"{document_id}.pdf"
        if document.status == "deleting":
            db.execute(delete(Chunk).where(Chunk.document_id == str(document_id)))
            raw_path.unlink(missing_ok=True)
            db.delete(document)
        else:
            stage_path = ROOT / "staging" / f"{document_id}.pdf"
            publish_job(db, document, stage_path, raw_path)
    return True


def publish_job(db: Session, document: Document, stage_path: Path, raw_path: Path) -> None:
    """Публикует документ или отмечает ошибку индексирования."""
    try:
        with db.begin_nested():
            publish(db, document, stage_path, raw_path)
    except Exception as error:
        logging.exception("Не удалось опубликовать %s", document.id)
        raw_path.unlink(missing_ok=True)
        document.status = "failed"
        document.error_code = str(error) if isinstance(error, DocumentFailure) else "index_failed"
        document.payload = None
    finally:
        stage_path.unlink(missing_ok=True)


def claim_job() -> UUID | None:
    """Выбирает свободное задание и отмечает начало обработки."""
    with SESSIONS.begin() as db:
        job = db.scalar(select(Document).where(
            Document.status.in_(("queued", "indexing", "deleting"))
        ).order_by(Document.created_at, Document.id).limit(1).with_for_update(skip_locked=True)
          .options(load_only(Document.id, Document.status)))
        if job is None:
            return None
        if job.status == "queued":
            job.status = "indexing"
        return job.id


def publish(db: Session, row: Document, stage: Path, raw: Path) -> None:
    """Публикует фрагменты и исходный файл."""
    stage_pdf(db, row, stage)
    with prepare_pdf(stage) as (searchable, ocr_applied):
        for chunk in index_chunks(searchable, row.id, row.document_date):
            db.add(Chunk(**chunk))
            db.flush()
    stage.replace(raw)
    row.status = "ready"
    row.payload = None
    row.ocr_applied = ocr_applied


def stage_pdf(db: Session, row: Document, stage: Path) -> None:
    """Записывает и проверяет исходный PDF."""
    if row.payload is None:
        source = download_source(db, row)
        try:
            with stage.open("wb") as stream:
                checksum = fetch_pdf(source, stream)
        except Exception as exc:
            raise DocumentFailure("download_failed") from exc
        if checksum != row.checksum:
            raise DocumentFailure("portal_changed")
    else:
        stage.write_bytes(row.payload)
    with stage.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise DocumentFailure("invalid_pdf")


def download_source(db: Session, row: Document) -> str:
    """Находит текущий адрес PDF по контрольной сумме задания."""
    if row.catalog_id is None and row.source:
        return row.source
    same_id = CatalogEntry.id == row.catalog_id
    url = db.scalar(select(CatalogEntry.url).where(
        CatalogEntry.checksum == row.checksum, CatalogEntry.available | same_id
    ).order_by(CatalogEntry.available.desc(), same_id.desc(), CatalogEntry.id).limit(1))
    if not url or row.catalog_id is None:
        raise DocumentFailure("portal_changed")
    return url


if __name__ == "__main__":
    if sys.argv[1:] == ["init"]:
        initialize()
    else:
        listen()
