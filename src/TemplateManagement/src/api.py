from contextlib import asynccontextmanager
from pathlib import PurePosixPath
from uuid import uuid4

import requests
from fastapi import FastAPI, APIRouter, Body, HTTPException, Query, Request, Response
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from starlette.concurrency import run_in_threadpool
from .docx_parts import read_parts
from .filestorage import read_file, save_file
from .models import Form, FormVersion, initialize_catalog, sessions

from .pdf_form import convert_pdf
from .portal import PortalCatalog, download
from .template_repository import TemplateRepository
from .template_routes import router as management_router
from .template_search import TemplateSearch

PORTAL_FORM_NOT_FOUND = "Бланк отсутствует в каталоге МФЦ."
TITLE_AND_FORM_REQUIRED = "Укажите название и выберите DOCX или PDF."
FORM_UPLOAD_TOO_LARGE = "Размер файла должен быть не больше 12 МБ."
FORM_NOT_FOUND = "Бланк не найден."
PORTAL_CATALOG_UNAVAILABLE = "Каталог МФЦ временно недоступен."
PORTAL_FORM_DOWNLOAD_FAILED = "Не удалось скачать бланк с портала."

router = APIRouter(prefix="/templates")
portal = PortalCatalog()
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_FORM_BYTES = 12 * 1024 * 1024


@router.get("/published")
def published_templates():
    """Возвращает названия и синонимы опубликованных шаблонов."""
    return TemplateRepository().list_templates()


@router.post("/search")
def search_templates(query: str = Body(embed=True, max_length=4000)):
    """Возвращает кандидатов для маршрутизации диалога."""
    return [candidate.published_choice() for candidate in TemplateSearch().search(query)]


@router.get("/catalog")
def catalog():
    """Отмечает бланки, по которым уже составлен шаблон."""
    items = current_catalog()
    active_form = Form.deleted_at.is_(None)
    not_uploaded = ~Form.id.startswith("upload_", autoescape=True)
    query = select(Form.source_url, Form.filename, Form.id).where(active_form, not_uploaded)
    with sessions().begin() as db:
        imported = {url or filename: key for url, filename, key in db.execute(query)}

    catalog_items = []
    for item in items.values():
        template_id = imported.get(item["url"]) or imported.get(item["filename"])
        catalog_items.append(dict(item, template=template_id))
    return catalog_items


@router.post("/catalog/{source}/import")
def import_form(source: str):
    """Сохраняет оригинал и открывает черновик бланка."""
    items = current_catalog()
    item = items.get(source)
    if not item:
        raise HTTPException(404, PORTAL_FORM_NOT_FOUND)

    active_form = Form.deleted_at.is_(None)
    same_url = Form.source_url == item["url"]
    no_source_url = Form.source_url.is_(None)
    not_uploaded = ~Form.id.startswith("upload_", autoescape=True)
    same_filename = Form.filename == item["filename"]
    bundled_match = and_(no_source_url, not_uploaded, same_filename)
    matching_form = or_(same_url, bundled_match)
    portal_first = Form.source_url.nulls_last()
    query = select(Form.id).where(active_form, matching_form).order_by(portal_first).limit(1)
    with sessions().begin() as db:
        existing_id = db.scalar(query)
    if existing_id:
        return {"id": existing_id}
    content = read_source(item)
    return ingest(item, content)


@router.post("/upload", status_code=201)
async def upload(request: Request, title: str = Query(min_length=1, max_length=500),
                 filename: str = Query(min_length=1, max_length=255)):
    """Принимает пользовательский бланк вместе с названием."""
    normalized_path = filename.replace("\\", "/")
    file_path = PurePosixPath(normalized_path)
    clean_title = title.strip()
    supported_extension = file_path.suffix.casefold() in {".docx", ".pdf"}
    if not clean_title or not supported_extension:
        raise HTTPException(422, TITLE_AND_FORM_REQUIRED)

    content = bytearray()
    async for block in request.stream():
        total_size = len(content) + len(block)
        if total_size > MAX_FORM_BYTES:
            raise HTTPException(413, FORM_UPLOAD_TOO_LARGE)
        content.extend(block)

    item = {"title": clean_title, "filename": file_path.name, "url": None}
    original = bytes(content)
    return await run_in_threadpool(ingest, item, original)


@router.get("/{key}/source")
def source_file(key: str):
    """Возвращает исходный файл шаблона."""
    with sessions().begin() as db:
        query = select(Form.file_key, Form.filename).where(Form.id == key, Form.deleted_at.is_(None))
        files = db.execute(query).mappings()
        row = files.one_or_none()
    if not row:
        raise HTTPException(404, FORM_NOT_FOUND)
    filename = row["filename"]
    is_pdf = filename.casefold().endswith(".pdf")
    mime = "application/pdf" if is_pdf else DOCX
    return Response(read_file(row["file_key"]), media_type=mime)


def current_catalog():
    """Получает доступные для скачивания бланки."""
    try:
        return portal.current()
    except (requests.RequestException, ValueError) as error:
        raise HTTPException(502, PORTAL_CATALOG_UNAVAILABLE) from error


def read_source(item):
    """Скачивает исходный бланк."""
    try:
        content = download(item["url"], MAX_FORM_BYTES)
    except requests.RequestException as error:
        raise HTTPException(502, PORTAL_FORM_DOWNLOAD_FAILED) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return content


def ingest(item, content):
    """Сохраняет загруженный файл как черновик."""
    draft = prepare_form(item["filename"], content)
    with sessions().begin() as db:
        return save_source(db, item, content, draft)


def prepare_form(filename, content):
    """Проверяет DOCX или конвертирует исходный PDF."""
    try:
        if filename.casefold().endswith(".pdf"):
            return convert_pdf(content)
        read_parts(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return None


def save_source(db, item, content, draft):
    """Связывает оригинал бланка с редактируемой копией."""
    source_url = item["url"]
    title = item["title"]
    prefix = "form_" if source_url else "upload_"
    template_id = prefix + uuid4().hex
    statement = insert(Form).values(
        id=template_id,
        source_url=source_url,
        filename=item["filename"],
        file_key=save_file(content),
        title=title,
        description=title,
    )
    statement = statement.on_conflict_do_nothing(index_elements=[Form.source_url]).returning(Form.id)
    saved_id = db.scalar(statement)
    if saved_id is None:
        existing_form = select(Form.id).where(Form.source_url == source_url)
        return {"id": db.scalar(existing_form)}
    if draft:
        draft_version = FormVersion(template_id=saved_id, revision=0, title=title, file_key=save_file(draft))
        db.add(draft_version)
    return {"id": saved_id}


@asynccontextmanager
async def lifespan(app):
    """Подготавливает каталог в PostgreSQL до приёма запросов."""
    await run_in_threadpool(initialize_catalog)
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.include_router(management_router)


@app.get("/health", include_in_schema=False, status_code=204)
def health() -> Response:
    return Response(status_code=204)
