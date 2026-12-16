from fastapi import APIRouter, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import and_, func, select, update
from .filestorage import read_file
from .models import Form, FormVersion, ProfileSource, sessions

from .template_requests import ComponentInput, TemplateInput
from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from . import template_repository
from template_contracts.docx_editor import DocxEditor
from template_contracts.template_models import FieldType, TemplateField

TEMPLATE_NOT_FOUND = "Шаблон не найден."
COMPONENT_NOT_FOUND = "Компонент не найден."

router = APIRouter(prefix="/templates")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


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
        raise HTTPException(404, TEMPLATE_NOT_FOUND)
    return Response(status_code=204)


@router.post("/components")
def add_component(data: ComponentInput):
    """Добавляет поле в общую библиотеку."""
    with sessions().begin() as db:
        definition = build_field_definition(db, {"key": "new_component", "type": FieldType.STRING}, data)
        return template_repository.create_component(db, {k: v for k, v in definition.items() if k != "key"})


@router.put("/components/{key}")
def update_component(key: str, data: ComponentInput):
    """Меняет настройки компонента в общей библиотеке."""
    with sessions().begin() as db:
        template_repository.lock_components(db)
        existing_definition = template_repository.components(db).get(key)
        if not existing_definition:
            raise HTTPException(404, COMPONENT_NOT_FOUND)
        definition = build_field_definition(db, existing_definition, data)
        template_repository.update_component(db, key, definition)
        return definition


@router.delete("/components/{key}", status_code=204)
def remove_component(key: str):
    """Убирает компонент из библиотеки, сохраняя старые версии шаблонов."""
    with sessions().begin() as db:
        template_repository.lock_components(db)
        if key not in template_repository.components(db):
            raise HTTPException(404, COMPONENT_NOT_FOUND)
        if not template_repository.remove_component(db, key):
            raise HTTPException(
                409, "Компонент используется в опубликованном шаблоне. Сначала уберите его из шаблона и сохраните изменения."
            )
    return Response(status_code=204)


def build_field_definition(db, existing_definition, field_settings):
    """Проверяет тип и ограничения существующего поля."""
    updated_settings = field_settings.model_dump(exclude_none=True, exclude={"key"})
    values = {**existing_definition, **updated_settings, "question": field_settings.question or None}
    if "profile_key" in field_settings.model_fields_set:
        values["profile_key"] = field_settings.profile_key
    try:
        field = TemplateField.model_validate(values)
        validate_source(db, field)
        if field.default is not None:
            try:
                FieldValidator.resolve_field_default(field)
            except FieldError:
                field.default = None
        return field.model_dump()
    except ValueError as error:
        message = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
        raise HTTPException(422, message.removeprefix("Value error, ")) from error


def validate_source(db, field: TemplateField) -> None:
    """Разрешает только совместимые поля из справочника профиля."""
    if field.profile_key is None:
        return
    source = db.get(ProfileSource, field.profile_key)
    expected_type = FieldType.STRING if field.type == FieldType.CHOICE else field.type
    if not source or source.type != expected_type:
        raise ValueError("Выберите совместимый источник автозаполнения.")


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
        raise HTTPException(404, TEMPLATE_NOT_FOUND)
    form = dict(row)
    form["content"] = read_file(form.pop("file_key"))
    return form


@router.get("/{key}/editor")
def editor(key: str):
    """Возвращает абзацы и компоненты для редактора."""
    with sessions().begin() as db:
        row = get_form(db, key)
        fields = available_fields(db, key, row["revision"])
        sources = template_repository.profile_sources(db)
    form = DocxEditor(row.pop("content"))
    return dict(row, blocks=form.blocks(), components=list(fields.values()), profile_sources=sources)


def available_fields(db, key, revision):
    """Учитывает настройки компонента в текущем бланке."""
    fields = template_repository.components(db)
    for binding in template_repository.bindings(db, key, revision):
        fields[binding["component_key"]] = binding["field"]
    return fields


def prepare_edited_form(db, key, data: TemplateInput, lock=False):
    """Проверяет версию и вносит изменения в копию DOCX."""
    row = get_form(db, key, lock)
    if row["revision"] != data.revision:
        raise HTTPException(409, "Другой сотрудник сохранил изменения. Откройте шаблон заново.")
    form = DocxEditor(row["content"])
    components = available_fields(db, key, data.revision)
    try:
        for change in data.fields:
            if change.key not in components:
                raise ValueError("Неизвестный компонент.")
            components[change.key] = build_field_definition(db, components[change.key], change)
        form.apply_paragraph_edits(data.edits, components)
        if set(form.keys()) - components.keys():
            raise ValueError("Документ содержит неизвестный компонент.")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return form, components


@router.post("/{key}/preview")
def preview(key: str, data: TemplateInput):
    """Показывает копию бланка с названиями полей."""
    with sessions().begin() as db:
        form, fields = prepare_edited_form(db, key, data)
        form.fill({k: "«" + fields[k]["label"] + "»" for k in form.keys()})
    return Response(form.serialize(), media_type=DOCX)


@router.post("/{key}/layout")
def layout(key: str, data: TemplateInput):
    """Возвращает размеченный DOCX для редактора."""
    with sessions().begin() as db:
        form, _ = prepare_edited_form(db, key, data)
    form.mark_layout()
    return Response(form.serialize(), media_type=DOCX)


@router.post("/{key}/publish")
def publish(key: str, data: TemplateInput):
    """Публикует DOCX и связи компонентов одной транзакцией."""
    with sessions().begin() as db:
        template_repository.lock_components(db)
        form, configured = prepare_edited_form(db, key, data, lock=True)
        keys = form.keys()
        if not keys:
            raise HTTPException(422, "Добавьте в бланк хотя бы один компонент.")
        shared = template_repository.components(db)
        fields = [(key, {k: v for k, v in configured[key].items() if v != shared[key].get(k)}) for key in keys]
        template_repository.version(db, key, data.revision + 1, data.title, form.serialize(), fields)
    return {"id": key, "revision": data.revision + 1}
