import re
from uuid import uuid4

from sqlalchemy import and_, func, select, update

from .filestorage import read_file, save_file
from .models import Binding, Component, Form, FormVersion, ProfileSource, sessions
from template_contracts.errors import DocumentError
from template_contracts.template_models import DocumentTemplate, TemplateChoice
from .template_search import TemplateIndexer


VERSIONED_TEMPLATE_ID = re.compile(r"([a-z][a-z0-9_]*?)__v(\d+)")


class TemplateRepository:
    def list_templates(self) -> list[TemplateChoice]:
        """Перечисляет версии, доступные для новых диалогов."""
        query = select(Form.id, Form.revision, Form.title, Form.description, Form.aliases).where(
            Form.revision > 0, Form.deleted_at.is_(None)
        ).order_by(Form.title)
        with sessions().begin() as db:
            return [TemplateChoice(id=key if revision == 1 else f"{key}__v{revision}",
                                   title=title, description=description, aliases=aliases)
                    for key, revision, title, description, aliases in db.execute(query)]

    def get(self, template_id):
        """Открывает версию, выбранную в начале диалога."""
        match = VERSIONED_TEMPLATE_ID.fullmatch(template_id or "")
        key, revision = (match[1], int(match[2])) if match else (template_id, 1)
        query = select(FormVersion.title, FormVersion.file_key, Form.description, Form.aliases,
                       Form.protected_fields).join(Form).where(
            FormVersion.template_id == key, FormVersion.revision == revision)
        with sessions().begin() as db:
            row = db.execute(query).mappings().one_or_none()
            if row is None:
                raise DocumentError("Шаблон недоступен.")
            fields = [item["field"] for item in bindings(db, key, revision)]
        metadata = dict(row)
        try:
            content = read_file(metadata.pop("file_key"))
        except OSError as error:
            raise DocumentError("Файл шаблона недоступен.") from error
        return DocumentTemplate(id=template_id, fields=fields, content=content, **metadata)


def version(db, template_id, revision, title, content, fields):
    """Публикует версию вместе с упорядоченными полями."""
    TemplateIndexer().index_template_title(db, template_id, title)
    db.add(FormVersion(template_id=template_id, revision=revision, title=title, file_key=save_file(content)))
    db.flush()
    for position, (key, overrides) in enumerate(fields):
        db.add(Binding(template_id=template_id, revision=revision, component_key=key,
                       position=position, overrides=overrides))
    db.execute(update(Form).where(Form.id == template_id).values(title=title, revision=revision))


def profile_sources(db):
    """Возвращает только метаданные источников для редактора."""
    query = select(ProfileSource.key, ProfileSource.label, ProfileSource.type).order_by(ProfileSource.label)
    return db.execute(query).mappings().all()


def components(db):
    """Возвращает действующую библиотеку полей."""
    query = select(Component).where(Component.deleted_at.is_(None)).order_by(
        Component.definition["label"].astext, Component.key)
    return {field.key: field.definition | {"profile_key": field.profile_key} for field in db.scalars(query)}


def create_component(db, field):
    """Создаёт независимый ключ нового поля."""
    key = "field_" + uuid4().hex
    definition = dict(key=key, **field)
    db.add(Component(key=key, profile_key=definition.get("profile_key"), definition=without_source(definition)))
    return definition


def without_source(definition):
    """Ключ источника хранится в отдельном столбце компонента."""
    return {key: value for key, value in definition.items() if key != "profile_key"}


def lock_components(db):
    """Согласует изменение библиотеки с публикацией шаблона."""
    db.execute(select(func.pg_advisory_xact_lock(384712982)))


def update_component(db, key, definition):
    """Сохраняет прежние настройки опубликованных версий."""
    component = db.scalars(select(Component).where(Component.key == key)).one()
    previous = component.definition | {"profile_key": component.profile_key}
    for binding in db.scalars(select(Binding).where(Binding.component_key == key)):
        binding.overrides = previous | binding.overrides
    component.profile_key = definition.get("profile_key")
    component.definition = without_source(definition)


def remove_component(db, key):
    """Удаляет поле, когда оно свободно во всех действующих версиях."""
    in_use = select(Binding.template_id).join(Form, and_(
        Form.id == Binding.template_id, Form.revision == Binding.revision
    )).where(Binding.component_key == key, Form.deleted_at.is_(None)).exists()
    return db.scalar(update(Component).where(Component.key == key, Component.deleted_at.is_(None),
                                             ~in_use).values(deleted_at=func.now()).returning(Component.key))


def bindings(db, template_id, revision):
    """Объединяет общие настройки и переопределения версии."""
    query = select(Binding.component_key, Component.definition, Component.profile_key, Binding.overrides).join(Component).where(
        Binding.template_id == template_id, Binding.revision == revision).order_by(Binding.position)
    return [{"component_key": key, "field": definition | {"profile_key": profile_key} | overrides}
            for key, definition, profile_key, overrides in db.execute(query)]
