from pathlib import PurePosixPath
from uuid import uuid4

import requests
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from ..errors import FieldError
from ..rendering.pdf import pdf_response
from ..rendering.validator import FieldValidator
from . import database as store
from .pdf_form import convert_pdf
from .portal import PortalCatalog, download
from .schemas import Bounds, FieldType, Identifier, TemplateField, Text
from .word import Edit, WordForm

router = APIRouter(prefix="/templates")
portal = PortalCatalog()
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_FORM_BYTES = 12 * 1024 * 1024


class ComponentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=160)
    required: bool = True
    question: str | None = Field(default=None, max_length=500)
    type: FieldType | None = None
    options: list[Text] | None = Field(default=None, max_length=100)
    constraints: Bounds | None = None


class FieldSettings(ComponentInput):
    key: Identifier


class TemplateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=0)
    edits: list[Edit] = Field(max_length=2000)
    fields: list[FieldSettings] = Field(default_factory=list, max_length=500)


def current_catalog():
    """Получает доступные для скачивания бланки."""
    try:
        return portal.current()
    except (requests.RequestException, ValueError) as error:
        raise HTTPException(502, "Каталог МФЦ временно недоступен.") from error


@router.get("/catalog")
def catalog():
    """Отмечает бланки, по которым уже составлен шаблон."""
    items = current_catalog()
    with store.connect() as db:
        rows = db.execute("""SELECT source_url,filename,id FROM form_templates
            WHERE deleted_at IS NULL AND left(id, 7) <> 'upload_'""").fetchall()
    imported = {row["source_url"] or row["filename"]: row["id"] for row in rows}
    return [dict(item, template=imported.get(item["url"]) or imported.get(item["filename"])) for item in items.values()]


@router.post("/catalog/{source}/import")
def import_form(source: str):
    """Сохраняет оригинал и открывает черновик бланка."""
    item = current_catalog().get(source)
    if not item:
        raise HTTPException(404, "Бланк отсутствует в каталоге МФЦ.")
    with store.connect() as db:
        existing = db.execute("""SELECT id FROM form_templates WHERE deleted_at IS NULL AND
            (source_url=%s OR (source_url IS NULL AND left(id, 7) <> 'upload_' AND filename=%s))
            ORDER BY source_url NULLS LAST LIMIT 1""",
                              (item["url"], item["filename"])).fetchone()
    if existing:
        return existing
    content, draft = read_source(item)
    with store.connect() as db:
        return save_source(db, item, content, draft)


def read_source(item):
    """Скачивает и проверяет исходный бланк."""
    try:
        content = download(item["url"], MAX_FORM_BYTES)
    except requests.RequestException as error:
        raise HTTPException(502, "Не удалось скачать бланк с портала.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return content, prepare_form(item["filename"], content)


def prepare_form(filename, content):
    """Проверяет DOCX или конвертирует исходный PDF."""
    try:
        if filename.casefold().endswith(".pdf"):
            return convert_pdf(content)
        WordForm(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return None


def ingest(item, content):
    """Сохраняет загруженный файл как черновик."""
    draft = prepare_form(item["filename"], content)
    with store.connect() as db:
        return save_source(db, item, content, draft)


@router.post("/upload", status_code=201)
async def upload(request: Request, title: str = Query(min_length=1, max_length=500),
                 filename: str = Query(min_length=1, max_length=255)):
    """Принимает пользовательский бланк вместе с названием."""
    filename = PurePosixPath(filename.replace("\\", "/")).name
    if not title.strip() or PurePosixPath(filename).suffix.casefold() not in {".docx", ".pdf"}:
        raise HTTPException(422, "Укажите название и выберите DOCX или PDF.")
    content = bytearray()
    async for block in request.stream():
        if len(content) + len(block) > MAX_FORM_BYTES:
            raise HTTPException(413, "Размер файла должен быть не больше 12 МБ.")
        content.extend(block)
    return await run_in_threadpool(ingest, dict(title=title.strip(), filename=filename, url=None), bytes(content))


def save_source(db, item, content, draft):
    """Связывает оригинал бланка с редактируемой копией."""
    prefix = "form_" if item["url"] else "upload_"
    added = db.execute("""INSERT INTO form_templates(id,source_url,filename,original,title,description)
        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(source_url) DO NOTHING RETURNING id""",
                       (prefix + uuid4().hex, item["url"], item["filename"], content,
                        item["title"], item["title"])).fetchone()
    if not added:
        return db.execute("SELECT id FROM form_templates WHERE source_url=%s", (item["url"],)).fetchone()
    if draft:
        store.version(db, added["id"], 0, item["title"], draft, [])
    return added


@router.get("")
def library():
    """Перечисляет опубликованные шаблоны и черновики."""
    with store.connect() as db:
        return db.execute("""SELECT id,title,revision,filename FROM form_templates
            WHERE deleted_at IS NULL ORDER BY title""").fetchall()


@router.delete("/{key}", status_code=204)
def remove(key: str):
    """Убирает шаблон из каталога, сохраняя версии для старых документов."""
    with store.connect() as db:
        changed = db.execute("""UPDATE form_templates SET deleted_at=now(),source_url=NULL
            WHERE id=%s AND deleted_at IS NULL RETURNING id""", (key,)).fetchone()
    if not changed:
        raise HTTPException(404, "Шаблон не найден.")
    return Response(status_code=204)


@router.post("/components")
def add_component(data: ComponentInput):
    """Добавляет поле в общую библиотеку."""
    definition = field_definition({"key": "new_component", "type": "string"}, data)
    with store.connect() as db:
        return store.create_component(db, {k: v for k, v in definition.items() if k != "key"})


@router.put("/components/{key}")
def update_component(key: str, data: ComponentInput):
    """Меняет настройки компонента в общей библиотеке."""
    with store.connect() as db:
        store.lock_components(db)
        previous = store.components(db).get(key)
        if not previous:
            raise HTTPException(404, "Компонент не найден.")
        definition = field_definition(previous, data)
        store.update_component(db, key, definition)
        return definition


@router.delete("/components/{key}", status_code=204)
def remove_component(key: str):
    """Убирает компонент из библиотеки, сохраняя старые версии шаблонов."""
    with store.connect() as db:
        store.lock_components(db)
        if key not in store.components(db):
            raise HTTPException(404, "Компонент не найден.")
        if not store.remove_component(db, key):
            raise HTTPException(409, "Компонент используется в опубликованном шаблоне. Сначала уберите его из шаблона и сохраните изменения.")
    return Response(status_code=204)


def field_definition(previous, data):
    """Проверяет тип и ограничения существующего поля."""
    values = {**previous, **data.model_dump(exclude_none=True, exclude={"key"}), "question": data.question or None}
    try:
        field = TemplateField.model_validate(values)
        if field.default is not None:
            try:
                FieldValidator.validate(field, field.default)
            except FieldError:
                field.default = None
        return field.model_dump()
    except ValueError as error:
        message = error.errors()[0]["msg"] if hasattr(error, "errors") else str(error)
        raise HTTPException(422, message.removeprefix("Value error, ")) from error


def get_form(db, key, lock=False):
    """Открывает опубликованный DOCX или скачанный оригинал."""
    query = """SELECT t.id,t.title,t.revision,t.filename,coalesce(v.content,t.original) AS content
        FROM form_templates t LEFT JOIN form_versions v ON t.id=v.template_id AND v.revision=t.revision
        WHERE t.id=%s AND t.deleted_at IS NULL"""
    row = db.execute(query + (" FOR UPDATE OF t" if lock else ""), (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Шаблон не найден.")
    return row


@router.get("/{key}/editor")
def editor(key: str):
    """Возвращает абзацы и компоненты для редактора."""
    with store.connect() as db:
        row = get_form(db, key)
        fields = available_fields(db, key, row["revision"])
    form = WordForm(row.pop("content"))
    return dict(row, blocks=form.blocks(), components=list(fields.values()))


@router.get("/{key}/source")
def source_file(key: str):
    """Возвращает исходный файл шаблона."""
    with store.connect() as db:
        row = db.execute("""SELECT original,filename FROM form_templates
            WHERE id=%s AND deleted_at IS NULL""", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Бланк не найден.")
    mime = "application/pdf" if row["filename"].casefold().endswith(".pdf") else DOCX
    return Response(row["original"], media_type=mime)


def available_fields(db, key, revision):
    """Учитывает настройки компонента в текущем бланке."""
    fields = store.components(db)
    for binding in store.bindings(db, key, revision):
        fields[binding["component_key"]] = binding["field"]
    return fields


def edited(db, key, data, lock=False):
    """Проверяет версию и вносит изменения в копию DOCX."""
    row = get_form(db, key, lock)
    if row["revision"] != data.revision:
        raise HTTPException(409, "Другой сотрудник сохранил изменения. Откройте шаблон заново.")
    form = WordForm(row["content"])
    components = available_fields(db, key, data.revision)
    try:
        for change in data.fields:
            if change.key not in components:
                raise ValueError("Неизвестный компонент.")
            components[change.key] = field_definition(components[change.key], change)
        form.edit(data.edits, components)
        if set(form.keys()) - components.keys():
            raise ValueError("Документ содержит неизвестный компонент.")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return form, components


@router.post("/{key}/preview")
def preview(key: str, data: TemplateInput, format: str = "docx"):
    """Показывает копию бланка с названиями полей."""
    with store.connect() as db:
        form, fields = edited(db, key, data)
        form.fill({k: "«" + fields[k]["label"] + "»" for k in form.keys()})
    content = form.serialize()
    return pdf_response(content) if format == "pdf" else Response(content, media_type=DOCX)


@router.post("/{key}/layout")
def layout(key: str, data: TemplateInput):
    """Возвращает размеченный DOCX для редактора."""
    with store.connect() as db:
        form, _ = edited(db, key, data)
    form.mark_layout()
    return Response(form.serialize(), media_type=DOCX)


@router.post("/{key}/publish")
def publish(key: str, data: TemplateInput):
    """Публикует DOCX и связи компонентов одной транзакцией."""
    with store.connect() as db:
        store.lock_components(db)
        form, configured = edited(db, key, data, lock=True)
        keys = form.keys()
        if not keys:
            raise HTTPException(422, "Добавьте в бланк хотя бы один компонент.")
        shared = store.components(db)
        fields = [(key, {k: v for k, v in configured[key].items() if v != shared[key].get(k)}) for key in keys]
        store.version(db, key, data.revision + 1, data.title, form.serialize(), fields)
    return {"id": key, "revision": data.revision + 1}
