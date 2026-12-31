import re
from dataclasses import dataclass

from sqlalchemy import and_, func, select, tuple_, update
from sqlalchemy.orm import Session
from template_contracts.errors import DocumentError
from template_contracts.template_models import DocumentTemplate, TemplateChoice

from .component_repository import get_component_definition
from .file_registry import save_template_file
from .models import Binding, Component, Form, FormVersion, sessions
from .template_file_storage import read_file

VERSIONED_TEMPLATE_ID = re.compile(r"([a-z][a-z0-9_]*?)__v(\d+)")


def published_form_filter():
    return and_(Form.revision > 0, Form.deleted_at.is_(None))


class TemplateRepository:
    def list_published_titles(self, limit: int) -> list[str]:
        title = func.trim(Form.title)
        query = (
            select(func.min(title))
            .where(published_form_filter(), title != "")
            .group_by(func.lower(title))
            .order_by(func.min(title))
            .limit(limit)
        )
        with sessions().begin() as db:
            return list(db.scalars(query))

    def list_templates(self) -> list[TemplateChoice]:
        """Перечисляет версии, доступные для новых диалогов."""
        query = (
            select(Form.id, Form.revision, Form.title, Form.description, Form.aliases)
            .where(published_form_filter())
            .order_by(Form.title)
        )
        with sessions().begin() as db:
            return [
                TemplateChoice(
                    id=key if revision == 1 else f"{key}__v{revision}",
                    title=title,
                    description=description,
                    aliases=aliases,
                )
                for key, revision, title, description, aliases in db.execute(query)
            ]

    def get_template(self, template_id: str, *, include_content: bool = True) -> DocumentTemplate:
        """Открывает версию, выбранную в начале диалога."""
        match = VERSIONED_TEMPLATE_ID.fullmatch(template_id or "")
        key, revision = (match[1], int(match[2])) if match else (template_id, 1)
        query = (
            select(FormVersion.title, FormVersion.file_key, Form.description, Form.aliases, Form.protected_fields)
            .join(Form)
            .where(FormVersion.template_id == key, FormVersion.revision == revision)
        )
        with sessions().begin() as db:
            row = db.execute(query).mappings().one_or_none()
            if row is None:
                raise DocumentError("Шаблон недоступен.")
            fields = [item["field"] for item in list_bindings(db, key, revision)]
        metadata = dict(row)
        file_key = metadata.pop("file_key")
        if not include_content:
            return DocumentTemplate(id=template_id, fields=fields, **metadata)
        try:
            content = read_file(file_key)
        except OSError as error:
            raise DocumentError("Файл шаблона недоступен.") from error
        return DocumentTemplate(id=template_id, fields=fields, content=content, **metadata)


@dataclass(frozen=True)
class Publication:
    template_id: str
    revision: int
    title: str
    content: bytes
    fields: list[tuple[str, dict]]


def save_version(db: Session, publication: Publication) -> None:
    template_id = publication.template_id
    revision = publication.revision
    title = publication.title
    db.add(
        FormVersion(
            template_id=template_id,
            revision=revision,
            title=title,
            file_key=save_template_file(db, publication.content),
        )
    )
    db.flush()
    for position, (key, overrides) in enumerate(publication.fields):
        db.add(
            Binding(
                template_id=template_id, revision=revision, component_key=key, position=position, overrides=overrides
            )
        )
    db.execute(update(Form).where(Form.id == template_id).values(title=title, revision=revision))


def list_bindings(db: Session, template_id: str, revision: int) -> list[dict]:
    """Объединяет общие настройки и переопределения версии."""
    query = (
        select(Component, Binding.overrides)
        .select_from(Binding)
        .join(Component)
        .where(Binding.template_id == template_id, Binding.revision == revision)
        .order_by(Binding.position)
    )
    return [
        {"component_key": component.key, "field": get_component_definition(component, overrides)}
        for component, overrides in db.execute(query)
    ]


def list_archived_fields(versions: list[tuple[str, int]]) -> list[dict]:
    """Возвращает только запрошенные редакции, в том числе снятые с публикации."""
    query = (
        select(FormVersion, Component, Binding.overrides)
        .select_from(Binding)
        .join(FormVersion)
        .join(Component, Binding.component_key == Component.key)
        .where(tuple_(Binding.template_id, Binding.revision).in_(versions))
        .order_by(Binding.template_id, Binding.revision, Binding.position)
    )
    with sessions()() as db:
        fields = []
        for version, component, overrides in db.execute(query):
            field = get_component_definition(component, overrides)
            fields.append(
                {
                    "templateId": version.template_id,
                    "revision": version.revision,
                    "title": version.title,
                    "key": component.key,
                    "caption": field.get("label") or component.key,
                    "profileKey": field.get("profile_key"),
                }
            )
    return fields


def list_forms():
    query = select(Form.id, Form.title, Form.revision, Form.filename).where(Form.deleted_at.is_(None))
    with sessions().begin() as db:
        return db.execute(query.order_by(Form.title)).mappings().all()


def archive_form(key: str) -> bool:
    with sessions().begin() as db:
        statement = update(Form).where(Form.id == key, Form.deleted_at.is_(None))
        changed = db.scalar(statement.values(deleted_at=func.now(), source_url=None).returning(Form.id))
    return changed is not None


def find_form(db: Session, key: str, lock: bool = False) -> dict | None:
    """Открывает опубликованный DOCX или скачанный оригинал."""
    query = (
        select(
            Form.id,
            Form.title,
            Form.revision,
            Form.filename,
            func.coalesce(FormVersion.file_key, Form.file_key).label("file_key"),
        )
        .outerjoin(FormVersion, and_(Form.id == FormVersion.template_id, Form.revision == FormVersion.revision))
        .where(Form.id == key, Form.deleted_at.is_(None))
    )
    if lock:
        query = query.with_for_update(of=Form)
    row = db.execute(query).mappings().one_or_none()
    return dict(row) if row else None


def list_published_forms():
    """Перечисляет доступные для распознавания версии."""
    query = select(Form.id, Form.revision, Form.title).where(published_form_filter()).order_by(Form.title, Form.id)
    with sessions()() as db:
        return db.execute(query).mappings().all()


@dataclass(frozen=True)
class PublishedForm:
    title: str
    file_key: str
    fields: list[dict]


def find_published_form(template_id: str, revision: int) -> PublishedForm | None:
    """Проверяет актуальность редакции перед извлечением и сохранением."""
    with sessions().begin() as db:
        form = find_form(db, template_id)
        if not form or revision < 1 or form["revision"] != revision:
            return None
        fields = [row["field"] for row in list_bindings(db, template_id, revision)]
        return PublishedForm(form["title"], form["file_key"], fields)
