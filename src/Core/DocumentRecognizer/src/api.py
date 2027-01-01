from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from llm.volgatech import VolgatechProvider
from starlette.concurrency import run_in_threadpool
from template_contracts.catalog import TemplateUnavailableError
from volgaask_logging import configure_logging

from .catalog import load_template
from .document_recognizer import DocumentRecognizer
from .field_extraction.validation import validate_fields
from .schemas import ExtractionRequest, FieldValidationRequest

MAX_FILE_BYTES = 12 * 1024 * 1024

configure_logging()

app = FastAPI(title="DocumentRecognizer")
recognizer = DocumentRecognizer(VolgatechProvider.for_recognition())


@app.post("/recognize")
async def recognize_document(request: Request):
    """Принимает файл заявления из Backend."""
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE_BYTES:
            raise HTTPException(413, "Файл превышает 12 МБ.")
        content.extend(chunk)
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    return await run_in_threadpool(recognizer.recognize, bytes(content), media_type)


@app.post("/extract")
def extract_document_fields(request: ExtractionRequest):
    """Извлекает значения при ручном выборе шаблона без повторного OCR."""
    return recognizer.extract(request)


@app.post("/validate")
def validate_document_fields(request: FieldValidationRequest):
    """Повторно проверяет отредактированные поля перед сохранением."""
    template = load_template(request.template_id, request.revision)
    return validate_fields(template.fields, request)


@app.exception_handler(TemplateUnavailableError)
async def handle_template_unavailable(request: Request, error: TemplateUnavailableError):
    return PlainTextResponse(str(error), status_code=409)


@app.exception_handler(ValueError)
async def handle_invalid_document(request: Request, error: ValueError):
    return PlainTextResponse(str(error), status_code=422)
