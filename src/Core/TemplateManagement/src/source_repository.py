from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .file_registry import save_template_file
from .models import Form, FormVersion, sessions


def load_imported_form_keys() -> dict[str, str]:
    active_form = Form.deleted_at.is_(None)
    not_uploaded = ~Form.id.startswith("upload_", autoescape=True)
    query = select(Form.source_url, Form.filename, Form.id).where(active_form, not_uploaded)
    with sessions().begin() as db:
        return {url or filename: key for url, filename, key in db.execute(query)}


def find_imported_form(item: dict) -> str | None:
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
        return db.scalar(query)


def find_source(key: str):
    with sessions().begin() as db:
        query = select(Form.file_key, Form.filename).where(Form.id == key, Form.deleted_at.is_(None))
        files = db.execute(query).mappings()
        return files.one_or_none()


def save_source(db: Session, item: dict, content: bytes, draft: bytes | None) -> dict:
    """Связывает оригинал бланка с редактируемой копией."""
    source_url = item["url"]
    title = item["title"]
    prefix = "form_" if source_url else "upload_"
    template_id = prefix + uuid4().hex
    statement = insert(Form).values(
        id=template_id,
        source_url=source_url,
        filename=item["filename"],
        file_key=save_template_file(db, content),
        title=title,
        description=title,
    )
    statement = statement.on_conflict_do_nothing(index_elements=[Form.source_url]).returning(Form.id)
    saved_id = db.scalar(statement)
    if saved_id is None:
        existing_form = select(Form.id).where(Form.source_url == source_url)
        return {"id": db.scalar(existing_form)}
    if draft:
        draft_version = FormVersion(template_id=saved_id, revision=0, title=title, file_key=save_template_file(db, draft))
        db.add(draft_version)
    return {"id": saved_id}
