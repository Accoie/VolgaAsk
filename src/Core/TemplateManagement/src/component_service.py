from pydantic import ValidationError
from sqlalchemy.orm import Session
from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from template_contracts.template_models import FieldType, TemplateField

from . import component_repository as repository
from .catalog_errors import EditConflictError, InvalidEditError, MissingRecordError
from .models import sessions
from .template_requests import ComponentInput

COMPONENT_NOT_FOUND = "Компонент не найден."


def add_component(component_input: ComponentInput):
    """Добавляет поле в общую библиотеку."""
    with sessions().begin() as db:
        definition = build_field_definition(db, {"key": "new_component", "type": FieldType.STRING}, component_input)
        return repository.create_component(db, {name: value for name, value in definition.items() if name != "key"})


def update_component(key: str, component_input: ComponentInput):
    """Меняет настройки компонента в общей библиотеке."""
    with sessions().begin() as db:
        repository.lock_components(db)
        component = repository.find_active_component(db, key)
        if component is None:
            raise MissingRecordError(COMPONENT_NOT_FOUND)
        previous = repository.get_component_definition(component)
        definition = build_field_definition(db, previous, component_input)
        repository.update_component(db, component, definition)
        return definition


def remove_component(key: str):
    """Убирает компонент из библиотеки, сохраняя старые версии шаблонов."""
    with sessions().begin() as db:
        repository.lock_components(db)
        if not repository.remove_component(db, key):
            if repository.find_active_component(db, key) is None:
                raise MissingRecordError(COMPONENT_NOT_FOUND)
            raise EditConflictError(
                "Компонент используется в опубликованном шаблоне. Сначала уберите его из шаблона и сохраните изменения."
            )


def build_field_definition(db: Session, existing_definition: dict, field_settings: ComponentInput) -> dict:
    """Проверяет тип и ограничения существующего поля."""
    updated_settings = field_settings.model_dump(exclude_none=True, exclude={"key"})
    values = {**existing_definition, **updated_settings, "description": field_settings.description or None}
    if "profile_key" in field_settings.model_fields_set:
        values["profile_key"] = field_settings.profile_key
    try:
        field = TemplateField.model_validate(values)
        validate_source(db, field)
        clear_invalid_default(field)
        return field.model_dump()
    except ValueError as error:
        message = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
        raise InvalidEditError(message.removeprefix("Value error, ")) from error


def clear_invalid_default(field: TemplateField) -> None:
    if field.default is None:
        return
    try:
        FieldValidator.resolve_field_default(field)
    except FieldError:
        field.default = None


def validate_source(db: Session, field: TemplateField) -> None:
    """Разрешает только совместимые поля из справочника профиля."""
    if field.profile_key is None:
        return
    source = repository.find_profile_source(db, field.profile_key)
    expected_type = FieldType.STRING if field.type == FieldType.CHOICE else field.type
    if not source or source.type != expected_type:
        raise ValueError("Выберите совместимый источник автозаполнения.")
