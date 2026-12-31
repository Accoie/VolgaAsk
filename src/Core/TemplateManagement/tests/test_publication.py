"""Публикация через API в отдельной схеме тестовой базы PostgreSQL с pgvector."""

import os
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from docx import Document
from fastapi.testclient import TestClient
from llm.embeddings import EMBEDDING_DIMENSIONS, Embedder
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from template_management import api, file_registry, models, template_file_storage
from template_management.template_search import TemplateSearch
from template_management.template_search.indexer import TemplateTitleEmbedding


@pytest.fixture
def catalog(monkeypatch, tmp_path):
    dsn = os.getenv("TEST_TEMPLATE_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_TEMPLATE_DATABASE_URL for PostgreSQL integration tests.")
    models.sessions.cache_clear()
    schema = "catalog_test_" + uuid4().hex
    url = make_url(dsn).set(drivername="postgresql+psycopg")
    engine = create_engine(url)
    try:
        with engine.begin() as db:
            public_tables = inspect(db).get_table_names(schema="public")
            if set(public_tables).intersection(models.Base.metadata.tables):
                pytest.fail("Use a dedicated test database without public catalog tables")
            db.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
            db.exec_driver_sql(f"CREATE SCHEMA {schema}")
        isolated = url.update_query_dict({"options": f"-c search_path={schema},public"})
        monkeypatch.setenv("TEMPLATE_DSN", isolated.render_as_string(hide_password=False))
        monkeypatch.setenv("EMBEDDINGS_URL", "http://embeddings.test")
        monkeypatch.setenv("TEMPLATE_STORAGE_ROOT", str(tmp_path))
        with TestClient(api.app) as client:
            yield client
    finally:
        if models.sessions.cache_info().currsize:
            models.sessions().kw["bind"].dispose()
            models.sessions.cache_clear()
        with engine.begin() as db:
            db.exec_driver_sql(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        engine.dispose()


@pytest.fixture
def draft(catalog, monkeypatch):
    vector = [1.0] * EMBEDDING_DIMENSIONS
    monkeypatch.setattr(Embedder, "embed_batch", Mock(return_value=[vector]))
    monkeypatch.setattr(Embedder, "embed_text", Mock(return_value=vector))
    component = catalog.post("/templates/components", json={"label": "ФИО", "profile_key": "full_name"})
    assert component.status_code == 200
    key = component.json()["key"]
    document = Document()
    document.add_paragraph("Заявитель: {{" + key + "}}")
    content = BytesIO()
    document.save(content)
    upload = catalog.post(
        "/templates/upload", params={"title": "Анкета", "filename": "form.docx"}, content=content.getvalue()
    )
    assert upload.status_code == 201
    return upload.json()["id"], key


def test_archiving_hides_form_but_preserves_the_version_for_started_dialogues(catalog, draft):
    form, field = draft
    path = f"/templates/{form}"
    component = f"/templates/components/{field}"
    assert catalog.get("/templates/published").json() == []
    publication = catalog.post(path + "/publish", json={"title": "Анкета", "revision": 0, "edits": []})
    assert publication.status_code == 200
    assert catalog.delete(component).status_code == 409
    assert [row["id"] for row in catalog.get("/templates/published").json()] == [form]
    assert [row["id"] for row in catalog.post("/internal/search", json={"query": "анкета"}).json()] == [form]

    assert catalog.delete(path).status_code == 204

    assert catalog.post("/internal/search", json={"query": "анкета"}).json() == []
    assert catalog.get(f"/internal/published/{form}/1").status_code == 404
    assert catalog.delete(component).status_code == 204
    saved = catalog.get(f"/internal/versions/{form}").json()
    assert saved["content"]
    assert saved["fields"][0]["profile_key"] == "full_name"


def test_stale_edit_cannot_overwrite_publication_or_change_autofill(catalog, draft):
    form, field = draft
    publish = f"/templates/{form}/publish"
    initial = {"title": "Анкета", "revision": 0, "edits": []}
    assert catalog.post(publish, json=initial).status_code == 200
    change = {"key": field, "label": "Заявитель", "profile_key": None}
    edited = dict(initial, revision=1, fields=[change])
    assert catalog.post(publish, json=edited).json()["revision"] == 2

    conflict = catalog.post(publish, json=dict(initial, revision=1, title="Устаревший вариант"))

    assert conflict.status_code == 409
    assert catalog.get(f"/internal/published/{form}/1").status_code == 404
    current = catalog.get(f"/internal/published/{form}/2").json()
    assert current["title"] == "Анкета"
    assert current["fields"][0]["profile_key"] is None
    assert "layout" not in current
    recognition = catalog.get(f"/internal/published/{form}/2?include_layout=true").json()
    assert recognition["layout"] == ["Заявитель: {{" + field + "}}"]
    assert "file_key" not in recognition
    original = catalog.get(f"/internal/versions/{form}/metadata").json()
    assert original["fields"][0]["profile_key"] == "full_name"
    assert catalog.get(f"/internal/versions/{form}__v3").status_code == 404


def test_search_ranks_current_titles_and_excludes_stale_embeddings(catalog, monkeypatch):
    query = [1.0, 0.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
    other = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
    monkeypatch.setattr(Embedder, "embed_text", Mock(return_value=query))
    with models.sessions().begin() as db:
        for key, revision, title, vector in [
            ("draft", 0, "draft", query),
            ("stale", 1, "old", query),
            ("other", 2, "other", other),
            ("target", 3, "target", query),
        ]:
            db.add(
                models.Form(id=key, revision=revision, title=key, description=key, file_key=key, filename=key + ".docx")
            )
            db.flush()
            db.add(TemplateTitleEmbedding(template_id=key, title=title, embedding=vector))

    matches = TemplateSearch().search("Анкета", limit=1)

    assert [(match.id, match.revision) for match in matches] == [("target", 3)]


def test_cleanup_after_rollback_protects_versions_and_uncommitted_reuse(catalog, tmp_path):
    with models.sessions().begin() as db:
        original = file_registry.save_template_file(db, b"source")
        version = file_registry.save_template_file(db, b"published")
        db.add(models.Form(id="first", file_key=original, title="First", filename="first.docx", description=""))
        db.flush()
        db.add(models.FormVersion(template_id="first", revision=1, title="First", file_key=version))
    with models.sessions()() as db:
        abandoned = file_registry.save_template_file(db, b"rolled back")
        db.rollback()
    for key in (original, version, abandoned):
        os.utime(template_file_storage.file_path(key), (0, 0))
    recent = template_file_storage.save_file(b"recent")
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("test")
    os.utime(unrelated, (0, 0))

    with models.sessions()() as pending:
        file_registry.save_template_file(pending, b"rolled back")
        file_registry.remove_orphans()
        assert template_file_storage.read_file(abandoned) == b"rolled back"
        pending.rollback()
    file_registry.remove_orphans()

    assert not template_file_storage.file_path(abandoned).exists()
    assert template_file_storage.read_file(original) == b"source"
    assert template_file_storage.read_file(version) == b"published"
    assert template_file_storage.read_file(recent) == b"recent"
    assert unrelated.exists()


def test_editor_returns_shared_definition_separately_from_field_override(catalog, draft):
    form, key = draft
    change = {"key": key, "label": "Получатель", "profile_key": None}
    body = {"title": "Анкета", "revision": 0, "edits": [], "fields": [change]}
    assert catalog.post(f"/templates/{form}/publish", json=body).status_code == 200

    editor = catalog.get(f"/templates/{form}/editor").json()
    local = next(field for field in editor["components"] if field["key"] == key)
    shared = next(field for field in editor["library_components"] if field["key"] == key)
    assert local["label"] == "Получатель"
    assert shared["label"] == "ФИО"
    assert shared["profile_key"] == "full_name"
