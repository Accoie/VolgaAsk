from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .schemas import AnonymizationError, ReviewError
from .service import DocumentReviewService

app = FastAPI()


class ReviewRequest(BaseModel):
    allow_external: bool = False


@app.post("/review/{chat_id}/{file_id}")
def review(chat_id: UUID, file_id: UUID, request: ReviewRequest):
    """Проверяет сохранённое заявление после обезличивания."""
    path = Path("/storage") / str(chat_id) / f"{file_id}.docx"
    if not path.is_file():
        raise HTTPException(404, "Документ не найден.")
    try:
        service = DocumentReviewService()
        if request.allow_external:
            return {"report": service.review(path, allow_external=True)}
        checked = service.check(path)
        return {"report": checked.message}
    except (AnonymizationError, ReviewError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(422, "Не удалось прочитать файл для проверки.") from exc
    except ValueError as exc:
        raise HTTPException(422, "Не удалось обработать содержимое DOCX для проверки.") from exc
