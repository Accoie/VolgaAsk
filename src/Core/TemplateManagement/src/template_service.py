from dataclasses import dataclass

from sqlalchemy.orm import Session
from template_contracts.docx_editor import DocxEditor

from . import component_repository, template_repository
from .catalog_errors import EditConflictError, InvalidEditError, MissingRecordError
from .component_service import build_field_definition
from .models import sessions
from .template_file_storage import read_file
from .template_requests import TemplateInput
from .template_search import TemplateIndexer

TEMPLATE_NOT_FOUND = "Шаблон не найден."


def get_form(db: Session, key: str, lock: bool = False) -> dict:
    form = template_repository.find_form(db, key, lock)
    if form is None:
        raise MissingRecordError(TEMPLATE_NOT_FOUND)
    form["content"] = read_file(form.pop("file_key"))
    return form


def load_editor(key: str) -> dict:
    """Возвращает абзацы и компоненты для редактора."""
    with sessions().begin() as db:
        row = get_form(db, key)
        library = component_repository.list_component_definitions(db)
        fields = list_available_fields(db, key, row["revision"], library)
        sources = component_repository.list_profile_sources(db)
    form = DocxEditor(row.pop("content"))
    return dict(
        row, blocks=form.blocks(), components=list(fields.values()), profile_sources=sources,
        library_components=list(library.values()),
    )


def list_available_fields(db: Session, key: str, revision: int, library: dict[str, dict]) -> dict[str, dict]:
    """Учитывает настройки компонента в текущем бланке."""
    fields = library.copy()
    for binding in template_repository.list_bindings(db, key, revision):
        fields[binding["component_key"]] = binding["field"]
    return fields


@dataclass(frozen=True)
class EditedForm:
    document: DocxEditor
    fields: dict[str, dict]
    library: dict[str, dict]

    def build_field_overrides(self, key: str) -> dict:
        shared = self.library[key]
        return {name: value for name, value in self.fields[key].items() if value != shared.get(name)}


def prepare_edited_form(db: Session, key: str, changes: TemplateInput, lock: bool = False) -> EditedForm:
    """Проверяет версию и вносит изменения в копию DOCX."""
    row = get_form(db, key, lock)
    if row["revision"] != changes.revision:
        raise EditConflictError("Другой сотрудник сохранил изменения. Откройте шаблон заново.")
    form = DocxEditor(row["content"])
    library = component_repository.list_component_definitions(db)
    components = list_available_fields(db, key, changes.revision, library)
    try:
        for change in changes.fields:
            if change.key not in components:
                raise ValueError("Неизвестный компонент.")
            components[change.key] = build_field_definition(db, components[change.key], change)
        form.apply_paragraph_edits(changes.edits, components)
        if set(form.field_keys()) - components.keys():
            raise ValueError("Документ содержит неизвестный компонент.")
    except ValueError as error:
        raise InvalidEditError(str(error)) from error
    return EditedForm(form, components, library)


def render_template_preview(key: str, changes: TemplateInput) -> bytes:
    """Показывает копию бланка с названиями полей."""
    with sessions().begin() as db:
        edited = prepare_edited_form(db, key, changes)
    form = edited.document
    form.fill({name: "«" + edited.fields[name]["label"] + "»" for name in form.field_keys()})
    return form.serialize()


def render_template_layout(key: str, changes: TemplateInput) -> bytes:
    """Возвращает размеченный DOCX для редактора."""
    with sessions().begin() as db:
        form = prepare_edited_form(db, key, changes).document
    form.mark_layout()
    return form.serialize()


def publish_template(key: str, changes: TemplateInput):
    """Публикует DOCX и связи компонентов одной транзакцией."""
    vector = TemplateIndexer.prepare_embedding(key, changes.title)
    with sessions().begin() as db:
        component_repository.lock_components(db)
        edited = prepare_edited_form(db, key, changes, lock=True)
        keys = edited.document.field_keys()
        if not keys:
            raise InvalidEditError("Добавьте в бланк хотя бы один компонент.")
        fields = [(name, edited.build_field_overrides(name)) for name in keys]
        publication = template_repository.Publication(
            key, changes.revision + 1, changes.title, edited.document.serialize(), fields,
        )
        TemplateIndexer.store_embedding(db, key, changes.title, vector)
        template_repository.save_version(db, publication)
    return {"id": key, "revision": changes.revision + 1}
