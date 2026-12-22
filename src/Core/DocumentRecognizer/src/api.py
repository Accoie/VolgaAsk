from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from llm.volgatech import VolgatechProvider
from starlette.concurrency import run_in_threadpool

from .catalog import TemplateUnavailable, load_template
from .schemas import Confirmation, ExtractionRequest
from .document_recognizer import DocumentRecognizer
from .field_extraction.validation import validate_fields


MAX_FILE_BYTES = 12 * 1024 * 1024
app = FastAPI(title="DocumentRecognizer")
recognizer = DocumentRecognizer(VolgatechProvider.for_recognition())


@app.post("/recognize")
async def recognize(request: Request):
    """Принимает файл заявления из Backend."""
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE_BYTES:
            raise HTTPException(413, "Файл превышает 12 МБ.")
        content.extend(chunk)
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    return await run_in_threadpool(recognizer.recognize, bytes(content), media_type)


@app.post("/extract")
def extract(request: ExtractionRequest):
    """Извлекает значения при ручном выборе шаблона без повторного OCR."""
    return recognizer.extract(request)


@app.post("/validate")
def validate(request: Confirmation):
    """Повторно проверяет отредактированные поля перед сохранением."""
    _, fields = load_template(request.template_id, request.revision)
    return validate_fields(fields, request)


@app.exception_handler(TemplateUnavailable)
async def unavailable(request: Request, error: TemplateUnavailable):
    return PlainTextResponse(str(error), status_code=409)


@app.exception_handler(ValueError)
async def invalid_document(request: Request, error: ValueError):
    return PlainTextResponse(str(error), status_code=422)
