import logging
import sys
from uuid import UUID

from sqlalchemy import delete, exists, insert, select
from sqlalchemy.orm import Session, sessionmaker

from consumer import ProcessingCommand, consume
from database.connection import create_db_engine
from database.models import Chunk, Document, DocumentAmendment
from database.schema import initialize_schema
from pipeline import DocumentError, DocumentFailure, process_pdf
from storage import original_path, resolve_pdf_path

INDEXABLE_STATUSES = {"queued", "indexing"}
logger = logging.getLogger(__name__)


class DocumentIndexer:
    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions

    def process_command(self, command: ProcessingCommand) -> None:
        if command.message_type == "delete_document":
            self.delete_document(command.document_id)
            return
        self.index_document(command.document_id, command.file_path)

    def index_document(self, document_id: UUID, file_path: str | None) -> None:
        """Обрабатывает PDF вне транзакции и сохраняет итог под блокировкой строки."""
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is None or document.status not in INDEXABLE_STATUSES:
                return
            document.status = "indexing"

        try:
            path = resolve_pdf_path(document_id, file_path)
            chunks, ocr_applied = process_pdf(path)
        except DocumentFailure as error:
            self._mark_failed(document_id, error.code)
            return
        except Exception:
            logger.exception("Не удалось обработать PDF документа %s", document_id)
            self._mark_failed(document_id, DocumentError.INDEX_FAILED)
            return

        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is None or document.status not in INDEXABLE_STATUSES:
                return
            self._save_chunks(db, document, chunks)
            document.status = "ready"
            document.ocr_applied = ocr_applied
            document.error_code = None

    def delete_document(self, document_id: UUID) -> None:
        """Удаляет документ и его индекс, затем удаляет PDF после коммита."""
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is not None and document.status != "deleting":
                return
            db.execute(delete(Chunk).where(Chunk.document_id == str(document_id)))
            if document is not None:
                db.delete(document)
        original_path(document_id).unlink(missing_ok=True)

    @staticmethod
    def _save_chunks(db: Session, document: Document, chunks: list[dict]) -> None:
        document_id = str(document.id)
        document_date = document.document_date.isoformat() if document.document_date else None
        amendment_exists = exists().where(DocumentAmendment.document_id == document.id)
        is_amendment = bool(db.scalar(select(amendment_exists)))
        db.execute(delete(Chunk).where(Chunk.document_id == document_id))
        db.execute(insert(Chunk), [
            dict(chunk, document_id=document_id, document_date=document_date, amendant=is_amendment)
            for chunk in chunks
        ])

    def _mark_failed(self, document_id: UUID, error_code: DocumentError) -> None:
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is None or document.status not in INDEXABLE_STATUSES:
                return
            document.status = "failed"
            document.error_code = error_code.value
        logger.warning("Документ %s не прошёл обработку: %s", document_id, error_code)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    engine = create_db_engine()
    if sys.argv[1:] == ["init"]:
        initialize_schema(engine)
    else:
        indexer = DocumentIndexer(sessionmaker(engine))
        consume(indexer.process_command)
