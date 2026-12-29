from uuid import uuid4

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from .models import Binding, Component, Form, ProfileSource

COMPONENT_LIBRARY_LOCK_ID = 384712982


def list_profile_sources(db: Session):
    """Возвращает только метаданные источников для редактора."""
    query = select(ProfileSource.key, ProfileSource.label, ProfileSource.type).order_by(ProfileSource.label)
    return db.execute(query).mappings().all()


def find_active_component(db: Session, key: str) -> Component | None:
    component = db.get(Component, key)
    if component is None or component.deleted_at is not None:
        return None
    return component


def list_component_definitions(db: Session) -> dict[str, dict]:
    """Возвращает действующую библиотеку полей."""
    query = (
        select(Component)
        .where(Component.deleted_at.is_(None))
        .order_by(Component.definition["label"].astext, Component.key)
    )
    return {field.key: get_component_definition(field) for field in db.scalars(query)}


def create_component(db: Session, field: dict) -> dict:
    """Создаёт независимый ключ нового поля."""
    key = "field_" + uuid4().hex
    definition = dict(key=key, **field)
    db.add(
        Component(
            key=key, profile_key=definition.get("profile_key"), definition=copy_without_profile_source(definition)
        )
    )
    return definition


def copy_without_profile_source(definition: dict) -> dict:
    """Ключ источника хранится в отдельном столбце компонента."""
    return {key: value for key, value in definition.items() if key != "profile_key"}


def lock_components(db: Session) -> None:
    """Согласует изменение библиотеки с публикацией шаблона."""
    db.execute(select(func.pg_advisory_xact_lock(COMPONENT_LIBRARY_LOCK_ID)))


def update_component(db: Session, component: Component, definition: dict) -> None:
    """Сохраняет прежние настройки опубликованных версий."""
    previous = get_component_definition(component)
    for binding in db.scalars(select(Binding).where(Binding.component_key == component.key)):
        binding.overrides = previous | binding.overrides
    component.profile_key = definition.get("profile_key")
    component.definition = copy_without_profile_source(definition)


def remove_component(db: Session, key: str) -> str | None:
    """Удаляет поле, когда оно свободно во всех действующих версиях."""
    in_use = (
        select(Binding.template_id)
        .join(Form, and_(Form.id == Binding.template_id, Form.revision == Binding.revision))
        .where(Binding.component_key == key, Form.deleted_at.is_(None))
        .exists()
    )
    return db.scalar(
        update(Component)
        .where(Component.key == key, Component.deleted_at.is_(None), ~in_use)
        .values(deleted_at=func.now())
        .returning(Component.key)
    )


def get_component_definition(component: Component, overrides: dict | None = None) -> dict:
    """Учитывает зафиксированные при публикации настройки редакции."""
    return component.definition | {"profile_key": component.profile_key} | (overrides or {})


def find_profile_source(db: Session, key: str) -> ProfileSource | None:
    return db.get(ProfileSource, key)
