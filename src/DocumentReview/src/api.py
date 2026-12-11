from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException

from .schemas import AnonymizationError, ReviewError, ReviewRequest
from .document_review_service import DocumentReviewService

DOCUMENT_NOT_FOUND = "Документ не найден."
REVIEW_FILE_READ_FAILED = "Не удалось прочитать файл для проверки."
REVIEW_DOCX_PROCESSING_FAILED = "Не удалось обработать содержимое DOCX для проверки."

app = FastAPI()


@app.post("/review/{chat_id}/{file_id}")
def review(chat_id: UUID, file_id: UUID, request: ReviewRequest) -> dict[str, str]:
    """Проверяет сохранённое заявление после обезличивания."""
    path = Path("/storage") / str(chat_id) / f"{file_id}.docx"
    if not path.is_file():
        raise HTTPException(404, DOCUMENT_NOT_FOUND)
    try:
        service = DocumentReviewService()
        if request.allow_external:
            return {"report": service.review(path, allow_external=True)}
        checked = service.check(path)
        return {"report": checked.message}
    except (AnonymizationError, ReviewError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(422, REVIEW_FILE_READ_FAILED) from exc
    except ValueError as exc:
        raise HTTPException(422, REVIEW_DOCX_PROCESSING_FAILED) from exc
