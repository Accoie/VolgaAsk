from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import and_, func, select, update
from template_actualizer.filestorage import read_file
from template_actualizer.models import Form, FormVersion, sessions

from ..errors import FieldError
from ..rendering.validator import FieldValidator
from . import database as store
from .schemas import Bounds, FieldType, Identifier, TemplateField, Text
from .word import Edit, WordForm

router = APIRouter(prefix="/templates")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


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


@router.get("")
def library():
    """Перечисляет опубликованные шаблоны и черновики."""
    with sessions().begin() as db:
        query = select(Form.id, Form.title, Form.revision, Form.filename).where(Form.deleted_at.is_(None))
        return db.execute(query.order_by(Form.title)).mappings().all()


@router.delete("/{key}", status_code=204)
def remove(key: str):
    """Убирает шаблон из каталога, сохраняя версии для старых документов."""
    with sessions().begin() as db:
        changed = db.scalar(update(Form).where(Form.id == key, Form.deleted_at.is_(None))
                            .values(deleted_at=func.now(), source_url=None).returning(Form.id))
    if not changed:
        raise HTTPException(404, "Шаблон не найден.")
    return Response(status_code=204)


@router.post("/components")
def add_component(data: ComponentInput):
    """Добавляет поле в общую библиотеку."""
    definition = field_definition({"key": "new_component", "type": FieldType.STRING}, data)
    with sessions().begin() as db:
        return store.create_component(db, {k: v for k, v in definition.items() if k != "key"})


@router.put("/components/{key}")
def update_component(key: str, data: ComponentInput):
    """Меняет настройки компонента в общей библиотеке."""
    with sessions().begin() as db:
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
    with sessions().begin() as db:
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
                FieldValidator.resolve_field_default(field)
            except FieldError:
                field.default = None
        return field.model_dump()
    except ValueError as error:
        message = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
        raise HTTPException(422, message.removeprefix("Value error, ")) from error


def get_form(db, key, lock=False):
    """Открывает опубликованный DOCX или скачанный оригинал."""
    query = select(Form.id, Form.title, Form.revision, Form.filename,
                   func.coalesce(FormVersion.file_key, Form.file_key).label("file_key")).outerjoin(
        FormVersion, and_(Form.id == FormVersion.template_id, Form.revision == FormVersion.revision)
    ).where(Form.id == key, Form.deleted_at.is_(None))
    if lock:
        query = query.with_for_update(of=Form)
    row = db.execute(query).mappings().one_or_none()
    if not row:
        raise HTTPException(404, "Шаблон не найден.")
    form = dict(row)
    form["content"] = read_file(form.pop("file_key"))
    return form


@router.get("/{key}/editor")
def editor(key: str):
    """Возвращает абзацы и компоненты для редактора."""
    with sessions().begin() as db:
        row = get_form(db, key)
        fields = available_fields(db, key, row["revision"])
    form = WordForm(row.pop("content"))
    return dict(row, blocks=form.blocks(), components=list(fields.values()))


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
def preview(key: str, data: TemplateInput):
    """Показывает копию бланка с названиями полей."""
    with sessions().begin() as db:
        form, fields = edited(db, key, data)
        form.fill({k: "«" + fields[k]["label"] + "»" for k in form.keys()})
    return Response(form.serialize(), media_type=DOCX)


@router.post("/{key}/layout")
def layout(key: str, data: TemplateInput):
    """Возвращает размеченный DOCX для редактора."""
    with sessions().begin() as db:
        form, _ = edited(db, key, data)
    form.mark_layout()
    return Response(form.serialize(), media_type=DOCX)


@router.post("/{key}/publish")
def publish(key: str, data: TemplateInput):
    """Публикует DOCX и связи компонентов одной транзакцией."""
    with sessions().begin() as db:
        store.lock_components(db)
        form, configured = edited(db, key, data, lock=True)
        keys = form.keys()
        if not keys:
            raise HTTPException(422, "Добавьте в бланк хотя бы один компонент.")
        shared = store.components(db)
        fields = [(key, {k: v for k, v in configured[key].items() if v != shared[key].get(k)}) for key in keys]
        store.version(db, key, data.revision + 1, data.title, form.serialize(), fields)
    return {"id": key, "revision": data.revision + 1}
