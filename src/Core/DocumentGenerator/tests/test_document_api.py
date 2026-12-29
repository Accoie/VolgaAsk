import base64
from dataclasses import dataclass
from io import BytesIO
from unittest.mock import Mock

import pytest
from document_generator import DocumentGenerator
from docx import Document
from fastapi.testclient import TestClient
from template_contracts.catalog import TemplateCandidate, TemplateUnavailableError
from template_contracts.template_models import DocumentTemplate, FieldConstraints, FieldType, TemplateField


@pytest.fixture
def catalog(monkeypatch):
    repository = Mock()
    choice = TemplateCandidate(id="form", title="Справка", revision=2, aliases=[], description="Справка")
    repository.search.return_value = [choice]
    monkeypatch.setattr("document_generator.document_generator.TemplateCatalogClient", lambda: repository)
    return repository


@pytest.fixture
def client(monkeypatch, catalog, model):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://model.test/api")
    from document_generator import api

    monkeypatch.setattr(api, "generator", DocumentGenerator(model))
    return TestClient(api.app)


def publish(catalog, *fields):
    choice = catalog.search.return_value[0].published_choice()
    template = DocumentTemplate(**choice.model_dump(), fields=list(fields))
    catalog.get_template_metadata.return_value = template
    source = Document()
    for field in fields:
        source.add_paragraph("{{" + field.key + "}}")
    content = BytesIO()
    source.save(content)
    catalog.get_template.return_value = template.model_copy(update={"content": content.getvalue()})


def send(client, question, **options):
    response = client.post("/message", json={"question": question, **options})
    assert response.status_code == 200
    return response.json()


def rendered_values(result):
    assert result["state"] == "GENERATED"
    document = Document(BytesIO(base64.b64decode(result["file"]["content"])))
    return [paragraph.text for paragraph in document.paragraphs]


def test_profile_asks_only_for_missing_choice_then_renders_selected_revision(client, catalog, request_json):
    publish(
        catalog,
        TemplateField(key="student", type=FieldType.STRING, profile_key="full_name"),
        TemplateField(key="form", type=FieldType.CHOICE, options=["очная", "заочная"]),
    )

    first = send(client, "Справка", mode="start")
    assert first["requestedKeys"] == ["full_name"]
    assert first["session"]["template_id"] == "form__v2"
    pending = send(client, "Справка", session=first["session"], profile={"full_name": "Иванов Иван"})
    assert pending["session"]["options"] == ["очная", "заочная"]
    assert pending["file"] is None
    assert "Иванов Иван" not in pending["answer"]
    catalog.get_template.assert_not_called()

    result = send(client, "заочная", mode="select", session=pending["session"])

    assert rendered_values(result) == ["Иванов Иван", "заочная"]
    assert "Иванов" not in result["answer"]
    catalog.get_template.assert_called_once_with("form__v2")
    request_json.assert_not_called()


def test_completed_profile_creates_file_without_confirmation(client, catalog, request_json):
    publish(catalog, TemplateField(key="student", type=FieldType.STRING, profile_key="full_name"))
    first = send(client, "Справка", mode="start")

    result = send(client, "Справка", session=first["session"], profile={"full_name": "Иванов Иван"})

    assert rendered_values(result) == ["Иванов Иван"]
    assert "Иванов" not in result["answer"]
    request_json.assert_not_called()


def test_certificate_uses_birth_year_and_study_start_without_requesting_full_birth_date(client, catalog, request_json):
    publish(
        catalog,
        TemplateField(key="year", type=FieldType.INTEGER, profile_key="birth_year"),
        TemplateField(key="start", type=FieldType.DATE, profile_key="study_start_date"),
    )
    first = send(client, "Справка", mode="start")
    assert first["requestedKeys"] == ["birth_year", "study_start_date"]

    profile = {"birth_year": 2004, "study_start_date": "2023-09-01"}
    result = send(client, "Справка", session=first["session"], profile=profile)

    assert rendered_values(result) == ["2004", "01.09.2023"]
    request_json.assert_not_called()


@pytest.mark.parametrize("mode", ["confirm", "select"])
def test_stale_action_cannot_generate_document(client, catalog, mode):
    response = client.post("/message", json={"question": "Да", "mode": mode})

    assert response.status_code == 409
    catalog.get_template.assert_not_called()


def test_missing_revision_keeps_answers_for_retry_without_repeating_selection(client, catalog):
    publish(catalog, TemplateField(key="form", type=FieldType.CHOICE, options=["очная", "заочная"]))
    catalog.get_template.side_effect = [TemplateUnavailableError("Бланк недоступен"), catalog.get_template.return_value]
    first = send(client, "Справка", mode="start")

    failed = send(client, "очная", mode="select", session=first["session"])

    assert failed["file"] is None
    assert failed["session"]["values"] == {"form": "очная"}
    assert failed["answer"] == "Бланк недоступен"
    retry = send(client, "Создать документ", mode="confirm", session=failed["session"])
    assert rendered_values(retry) == ["очная"]
    catalog.search.assert_called_once()


def test_legacy_draft_can_be_completed_without_reusing_old_file(client, catalog):
    publish(catalog, TemplateField(key="count", type=FieldType.INTEGER))
    draft = {"state": "REVIEW", "template_id": "form__v2", "output_path": "old.docx", "values": {"count": 3}}

    result = send(client, "Создать документ", mode="confirm", session=draft)

    assert rendered_values(result) == ["3"]
    assert "output_path" not in result["session"]


def test_revision_recreates_docx_only_for_an_actual_change(client, catalog, request_json):
    publish(catalog, TemplateField(key="form", type=FieldType.CHOICE, options=["очная", "заочная"]))
    first = send(client, "Справка", mode="start")
    original = send(client, "очная", mode="select", session=first["session"])
    update = dict(action="update", replacements=[], restore_fields=[], reply="", reply_state="GENERATED")
    request_json.side_effect = [dict(update, updates={"form": value}) for value in ("очная", "заочная")]

    unchanged = send(client, "очная", mode="revise", session=original["session"])
    changed = send(client, "заочная", mode="revise", session=original["session"])

    assert unchanged["file"] is None
    assert rendered_values(changed) == ["заочная"]
    assert rendered_values(original) == ["очная"]


@pytest.fixture
def count_session(client, catalog):
    publish(catalog, TemplateField(key="count", type=FieldType.INTEGER))
    return send(client, "Справка", mode="start")["session"]


def test_integer_is_taken_from_user_without_model(client, count_session, request_json):
    result = send(client, "2", session=count_session)

    assert rendered_values(result) == ["2"]
    request_json.assert_not_called()


@dataclass(frozen=True)
class NumberExtraction:
    text: str
    quote: str
    number: int


@pytest.mark.parametrize(
    "extraction",
    [
        NumberExtraction("Нужно 2 копии", "2", 8),
        NumberExtraction("Нужно две копии", "две копии", 8),
        NumberExtraction("Нужно 12 копий", "2", 2),
        NumberExtraction("Нужно 2.5", "2", 2),
        NumberExtraction("Нужно 2 или 3 копии", "2", 2),
        NumberExtraction("Нужно две копии", "копии", 2),
        NumberExtraction("Нужно двадцать две копии", "две", 2),
    ],
)
def test_unverified_number_cannot_reach_docx(client, count_session, request_json, extraction: NumberExtraction):
    request_json.return_value = dict(
        action="update",
        updates={"count": extraction.number},
        evidence={"count": extraction.quote},
        replacements=[],
        restore_fields=[],
        reply="",
        reply_state="GENERATED",
    )

    result = send(client, extraction.text, session=count_session)

    assert result["file"] is None
    assert result["session"]["values"] == {}
    assert result["state"] == "COLLECTING_DATA"


def test_identical_titles_use_exact_selected_revision(client, catalog, request_json):
    first = catalog.search.return_value[0]
    second = first.model_copy(update={"id": "second", "description": "Для фонда"})
    catalog.search.return_value.append(second)
    request_json.return_value = dict(
        template_id=None,
        candidates=["form__v2", "second__v2"],
        reply="Выберите справку",
    )
    offered = send(client, "Какие справки есть?", mode="start")
    catalog.get_template_metadata.return_value = DocumentTemplate(
        **second.published_choice().model_dump(), fields=[TemplateField(key="reason", type=FieldType.STRING)]
    )

    result = send(client, "Справка", mode="select", session=offered["session"], selectedTemplateId="second__v2")

    assert result["session"]["template_id"] == "second__v2"
    assert result["session"]["candidates"] == []
    catalog.get_template_metadata.assert_called_once_with("second__v2")
    request_json.assert_called_once()
    stale = client.post(
        "/message",
        json=dict(question="Справка", mode="select", session=offered["session"], selectedTemplateId="second__v3"),
    )
    assert stale.status_code == 409


@pytest.mark.parametrize(("value", "accepted"), [("2027-03-01", True), ("2027-03-02", False)])
def test_generator_checks_normalized_date_before_rendering(client, catalog, request_json, value, accepted):
    publish(catalog, TemplateField(key="date", type=FieldType.DATE))
    pending = send(client, "Справка", mode="start")
    request_json.return_value = dict(
        action="update",
        updates={"date": value},
        evidence={"date": "01.03.2027"},
        replacements=[],
        restore_fields=[],
        reply="",
        reply_state="GENERATED",
    )

    result = send(client, "Укажите 01.03.2027", session=pending["session"])

    if accepted:
        assert rendered_values(result) == ["01.03.2027"]
    else:
        assert result["file"] is None
        assert result["session"]["values"] == {}


def test_prepare_only_does_not_render_a_template_without_profile_keys(client, catalog):
    publish(catalog, TemplateField(key="reason", type=FieldType.STRING, description="Причина обращения"))

    first = send(client, "Справка", mode="start", prepareOnly=True)

    assert first["requestedKeys"] == []
    assert first["file"] is None
    catalog.get_template.assert_not_called()
    pending = send(client, "Справка", session=first["session"], profile={})
    assert pending["session"]["template_id"] == first["session"]["template_id"]
    assert pending["file"] is None


def test_failed_revision_keeps_both_original_values_and_the_generated_file(client, catalog, request_json):
    publish(
        catalog,
        TemplateField(key="person", type=FieldType.STRING, default="Петров"),
        TemplateField(
            key="code", type=FieldType.STRING, default="123", constraints=FieldConstraints(pattern="[0-9]{3}")
        ),
    )
    original = send(client, "Справка", mode="start")
    request_json.return_value = dict(
        action="update",
        updates={"person": "Иванов", "code": "5"},
        replacements=[],
        restore_fields=[],
        reply="",
        reply_state="GENERATED",
    )

    result = send(client, "Фамилия Иванов, код 5", mode="revise", session=original["session"])

    assert result["state"] == "GENERATED"
    assert result["file"] is None
    assert result["session"]["values"] == {"person": "Петров", "code": "123"}
    assert result["session"]["changes"] == []
    assert "code" in result["answer"]
