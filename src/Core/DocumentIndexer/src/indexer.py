from uuid import UUID, uuid4

from chunk_types import EmbeddedDocumentChunk
from database.models import Chunk, Document, DocumentAmendment, DocumentUpdate, OutboxMessage
from pipeline import DocumentError, DocumentProcessingError, process_pdf
from sqlalchemy import delete, exists, insert, select, update
from sqlalchemy.orm import Session, sessionmaker
from storage import original_pdf_path, resolve_pdf_path, uploaded_pdf_path
from volgaask_logging import get_logger

INDEXABLE_STATUSES = {"queued", "indexing"}
logger = get_logger(__name__)


class DocumentIndexer:
    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions

    def index_document(self, document_id: UUID, file_path: str | None) -> None:
        if not self._start_indexing(document_id):
            return

        try:
            path = resolve_pdf_path(document_id, file_path)
            chunks, ocr_applied = process_pdf(path)
        except DocumentProcessingError as error:
            if error.retryable:
                raise
            self.mark_failed(document_id, error.code)
            return
        except ValueError:
            logger.exception("Некорректные данные PDF документа %s", document_id)
            self.mark_failed(document_id, DocumentError.INDEX_FAILED)
            return

        self._save_index(document_id, chunks, ocr_applied)

    def _start_indexing(self, document_id: UUID) -> bool:
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)

            if document is None or document.status not in INDEXABLE_STATUSES:
                return False

            document.status = "indexing"

        return True

    def _save_index(
        self,
        document_id: UUID,
        chunks: list[EmbeddedDocumentChunk],
        ocr_applied: bool,
    ) -> None:
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)

            if document is None or document.status not in INDEXABLE_STATUSES:
                return

            self._replace_previous_version(db, document)
            self._save_chunks(db, document, chunks)

            document.status = "ready"
            document.ocr_applied = ocr_applied
            document.error_code = None

    @staticmethod
    def _replace_previous_version(db: Session, document: Document) -> None:
        pending = db.get(DocumentUpdate, document.id)
        if pending is None:
            return

        previous = db.get(Document, pending.previous_id, with_for_update=True)
        if (
            previous is None
            or previous.status != "ready"
            or previous.catalog_document_id != document.catalog_document_id
        ):
            raise ValueError("Исходный документ для обновления недоступен")

        links = update(DocumentAmendment)
        db.execute(links.where(DocumentAmendment.document_id == previous.id).values(document_id=document.id))
        db.execute(
            links.where(DocumentAmendment.target_document_id == previous.id).values(target_document_id=document.id)
        )
        db.execute(delete(Chunk).where(Chunk.document_id == str(previous.id)))
        db.delete(pending)
        db.flush()
        db.delete(previous)
        db.add(OutboxMessage(message_id=uuid4(), message_type="delete_document", document_id=previous.id))

    def delete_document(self, document_id: UUID) -> None:
        """Удаляет документ и его индекс, затем удаляет PDF после коммита."""
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is not None and document.status != "deleting":
                return
            db.execute(delete(Chunk).where(Chunk.document_id == str(document_id)))
            if document is not None:
                db.delete(document)
        original_pdf_path(document_id).unlink(missing_ok=True)
        uploaded_pdf_path(document_id).unlink(missing_ok=True)

    @staticmethod
    def _save_chunks(db: Session, document: Document, chunks: list[EmbeddedDocumentChunk]) -> None:
        document_id = str(document.id)
        document_date = document.document_date.isoformat() if document.document_date else None
        amendment_exists = exists().where(DocumentAmendment.document_id == document.id)
        is_amendment = bool(db.scalar(select(amendment_exists)))
        db.execute(delete(Chunk).where(Chunk.document_id == document_id))
        db.execute(
            insert(Chunk),
            [
                dict(chunk, document_id=document_id, document_date=document_date, amendant=is_amendment)
                for chunk in chunks
            ],
        )

    def mark_failed(self, document_id: UUID, error_code: DocumentError) -> None:
        """Поздняя ошибка не должна менять уже опубликованный или удаляемый документ."""
        expected = {"deleting"} if error_code == DocumentError.DELETE_FAILED else INDEXABLE_STATUSES
        with self.sessions.begin() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document is None or document.status not in expected:
                return
            db.execute(delete(DocumentUpdate).where(DocumentUpdate.document_id == document_id))
            document.status = "failed"
            document.error_code = error_code.value
        logger.warning("Документ %s не прошёл обработку: %s", document_id, error_code)
