import asyncio
from contextlib import asynccontextmanager
from pathlib import PurePosixPath

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from volgaask_logging import configure_logging

from . import source_repository, source_service
from .catalog_errors import EditConflictError, InvalidEditError, MissingRecordError, PortalUnavailableError
from .file_registry import maintain_storage
from .models import initialize_catalog
from .published import router as published_router
from .template_file_storage import read_file
from .template_repository import TemplateRepository
from .template_routes import DOCX
from .template_routes import router as management_router

configure_logging()
router = APIRouter(prefix="/templates")


@router.get("/published/titles")
def list_published_titles(limit: int = Query(ge=1, le=100)) -> list[str]:
    return TemplateRepository().list_published_titles(limit)


@router.get("/published")
def published_templates():
    """Возвращает названия и синонимы опубликованных шаблонов."""
    return TemplateRepository().list_templates()


@router.get("/catalog")
def catalog():
    """Отмечает бланки, по которым уже составлен шаблон."""
    return source_service.catalog()


@router.post("/catalog/{source}/import")
def import_form(source: str):
    return source_service.import_form(source)


@router.post("/upload", status_code=201)
async def upload_template(request: Request, title: str = Query(min_length=1, max_length=500),
                 filename: str = Query(min_length=1, max_length=255)):
    """Принимает пользовательский бланк вместе с названием."""
    normalized_path = filename.replace("\\", "/")
    file_path = PurePosixPath(normalized_path)
    clean_title = title.strip()
    is_docx = file_path.suffix.casefold() == ".docx"
    if not clean_title or not is_docx:
        raise HTTPException(422, "Укажите название и выберите DOCX.")

    content = bytearray()
    async for block in request.stream():
        total_size = len(content) + len(block)
        if total_size > source_service.MAX_FORM_BYTES:
            raise HTTPException(413, "Размер файла должен быть не больше 12 МБ.")
        content.extend(block)

    item = {"title": clean_title, "filename": file_path.name, "url": None}
    original = bytes(content)
    return await run_in_threadpool(source_service.ingest_template, item, original)


@router.get("/{key}/source")
def download_template_source(key: str):
    """Возвращает исходный файл шаблона."""
    row = source_repository.find_source(key)
    if not row:
        raise HTTPException(404, "Бланк не найден.")
    filename = row["filename"]
    # Ранее импортированные шаблоны могут иметь оригинал в PDF.
    is_pdf = filename.casefold().endswith(".pdf")
    mime = "application/pdf" if is_pdf else DOCX
    return Response(read_file(row["file_key"]), media_type=mime)


@asynccontextmanager
async def lifespan(app):
    """Подготавливает каталог в PostgreSQL до приёма запросов."""
    await run_in_threadpool(initialize_catalog)
    stop = asyncio.Event()
    cleanup = asyncio.create_task(maintain_storage(stop))
    try:
        yield
    finally:
        stop.set()
        await cleanup


ERROR_STATUS = {MissingRecordError: 404, InvalidEditError: 422, EditConflictError: 409, PortalUnavailableError: 502}


async def handle_catalog_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=ERROR_STATUS[type(error)])


app = FastAPI(lifespan=lifespan)
for error_type in ERROR_STATUS:
    app.add_exception_handler(error_type, handle_catalog_error)
app.include_router(router)
app.include_router(published_router)
app.include_router(management_router)


@app.get("/health", include_in_schema=False, status_code=204)
def health() -> Response:
    return Response(status_code=204)
