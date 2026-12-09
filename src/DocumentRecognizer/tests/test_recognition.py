from unittest.mock import Mock

import pytest
from document_generator.document_templates.models import FieldConstraints, FieldType, TemplateField
from llm.volgatech import VolgatechError

from document_recognizer import service
from document_recognizer.schemas import Confirmation, ExtractionRequest, PublishedTemplate, TextBlock
from document_recognizer.service import DocumentRecognizer, supported_values, validate_fields


@pytest.fixture
def template(monkeypatch):
    published = PublishedTemplate(id="sample", revision=3, title="Заявление")
    monkeypatch.setattr(service, "published_templates", lambda: [published])
    return published


@pytest.fixture
def fields(monkeypatch):
    definitions = [
        TemplateField(key="group", type=FieldType.STRING, constraints=FieldConstraints(pattern=r"Г-\d+")),
        TemplateField(key="year", type=FieldType.INTEGER, constraints=FieldConstraints(min=1, max=6)),
        TemplateField(key="comment", type=FieldType.STRING, required=False),
    ]
    monkeypatch.setattr(service, "load_template", lambda template_id, revision: ("Заявление", definitions))
    return definitions


def test_recognizes_fields_of_published_revision(monkeypatch, template, fields):
    # Arrange
    block = TextBlock(text="Г-11 2 курс", confidence=0.95, corners=[(0, 0), (30, 0), (30, 20), (0, 20)])
    monkeypatch.setattr(service, "recognize_lines", lambda _: [block])
    model = Mock()
    model.request_json.side_effect = [
        {"template_id": "sample"},
        {"items": [{"key": "group", "value": "Г-11", "evidence": "Г-11"},
                   {"key": "year", "value": 2, "evidence": "2 курс"}]},
    ]

    # Act
    result = DocumentRecognizer(model).recognize(b"photo")

    # Assert
    assert result.extracted is not None
    assert result.extracted.values == {"group": "Г-11", "year": 2, "comment": None}
    assert result.extracted.revision == template.revision
    assert not result.extracted.errors
    assert result.blocks == [block]
    assert model.request_json.call_count == 2


def test_unknown_template_leaves_catalog_for_manual_selection(monkeypatch, template):
    # Arrange
    monkeypatch.setattr(service, "recognize_lines", lambda _: [TextBlock(text="Бланк", confidence=0.8, corners=[])])
    model = Mock()
    model.request_json.return_value = {"template_id": "deleted"}

    # Act
    result = DocumentRecognizer(model).recognize(b"photo")

    # Assert
    assert result.extracted is None
    assert result.templates == [template]
    model.request_json.assert_called_once()


def test_employee_template_replaces_initial_choice_using_original_ocr(monkeypatch):
    # Arrange
    initial = PublishedTemplate(id="scholarship", revision=2, title="Социальная стипендия")
    chosen = PublishedTemplate(id="aid", revision=4, title="Материальная помощь")
    text = "Прошу оказать материальную помощь в связи с оформлением социальной стипендии."
    block = TextBlock(text=text, confidence=0.9, corners=[])
    ocr = Mock(return_value=[block])
    monkeypatch.setattr(service, "recognize_lines", ocr)
    monkeypatch.setattr(service, "published_templates", lambda: [initial, chosen])
    definitions = {
        (initial.id, initial.revision): (initial.title, [TemplateField(key="scholarship_type", type=FieldType.STRING)]),
        (chosen.id, chosen.revision): (chosen.title, [TemplateField(key="reason", type=FieldType.STRING)]),
    }
    monkeypatch.setattr(service, "load_template", lambda template_id, revision: definitions[template_id, revision])
    model = Mock()
    model.request_json.side_effect = [
        {"template_id": initial.id}, {"items": []},
        {"items": [{"key": "reason", "value": "оформлением социальной стипендии", "evidence": text}]},
    ]
    recognizer = DocumentRecognizer(model)

    # Act
    first = recognizer.recognize(b"photo")
    corrected = recognizer.extract(ExtractionRequest(template_id=chosen.id, revision=chosen.revision,
                                                     text="\n".join(line.text for line in first.blocks)))

    # Assert
    assert first.extracted is not None and first.extracted.template_id == initial.id
    assert (corrected.template_id, corrected.revision) == (chosen.id, chosen.revision)
    assert corrected.values == {"reason": "оформлением социальной стипендии"}
    prompt, context, _ = model.request_json.call_args.args
    assert prompt == service.EXTRACT_FIELDS
    schema, ocr_text = context
    assert schema["template_title"] == chosen.title and ocr_text == text
    assert model.request_json.call_count == 3
    ocr.assert_called_once_with(b"photo")


def test_manual_selection_still_opens_fields_when_model_is_unavailable(fields):
    # Arrange
    model = Mock()
    model.request_json.side_effect = VolgatechError("timeout")
    request = ExtractionRequest(template_id="sample", revision=1, text="Заявление")

    # Act
    result = DocumentRecognizer(model).extract(request)

    # Assert
    assert result.fields == fields
    assert result.notice
    assert set(result.errors) == {"group", "year"}


def test_empty_photo_allows_manual_entry_without_llm(monkeypatch, template):
    # Arrange
    monkeypatch.setattr(service, "recognize_lines", lambda _: [])
    model = Mock()

    # Act
    result = DocumentRecognizer(model).recognize(b"photo")

    # Assert
    assert result.templates == [template]
    assert result.notice
    model.request_json.assert_not_called()


def test_rejects_unconfirmed_or_conflicting_extractions(fields):
    # Arrange
    reply = {"items": [
        {"key": "group", "value": "Г-11", "evidence": "Г-11"},
        {"key": "group", "value": "Г-12", "evidence": "Г-12"},
        {"key": "comment", "value": "помощь", "evidence": "Г-11"},
        {"key": "year", "value": 1, "evidence": "12"},
        {"key": "unexpected", "value": 12, "evidence": "12"},
    ]}

    # Act
    values, sources = supported_values(reply, fields, "Г-11 или Г-12")

    # Assert
    assert values == {"group": None}
    assert sources == {}


def test_extracts_only_choices_listed_in_template():
    # Arrange
    fields = [TemplateField(key="delivery", type=FieldType.CHOICE, options=["Самовывоз", "Почта"])]
    reply = {"items": [
        {"key": "delivery", "value": "Курьер", "evidence": "Доставка курьером"},
        {"key": "delivery", "value": True, "evidence": "Да"},
        {"key": "delivery", "value": "Самовывоз", "evidence": "Заберу сам"},
    ]}

    # Act
    values, sources = supported_values(reply, fields, "Доставка курьером\nДа\nЗаберу сам")

    # Assert
    assert values == {"delivery": "Самовывоз"}
    assert sources == {"delivery": [2]}


def test_accepts_text_from_adjacent_ocr_lines(fields):
    # Arrange
    text = "Обоснование: участие в\nнаучной  конференции"
    value = "участие в научной конференции"
    reply = {"items": [{"key": "comment", "value": value, "evidence": "Обоснование: " + value}]}

    # Act
    values, sources = supported_values(reply, fields, text)

    # Assert
    assert values == {"comment": value}
    assert sources == {"comment": [0, 1]}


def test_rejects_proposal_that_skips_words_between_ocr_lines(fields):
    # Arrange
    text = "участие в\nспортивной или научной конференции"
    value = "участие в научной конференции"
    reply = {"items": [{"key": "comment", "value": value, "evidence": text}]}

    # Act
    values, sources = supported_values(reply, fields, text)

    # Assert
    assert values == {}
    assert sources == {}


def test_locates_repeated_value_using_its_evidence(fields):
    # Arrange
    text = "Вариант: 2\n\nУчебный курс: 2"
    reply = {"items": [{"key": "year", "value": 2, "evidence": "Учебный курс: 2"}]}

    # Act
    values, sources = supported_values(reply, fields, text)

    # Assert
    assert values == {"year": 2}
    assert sources == {"year": [2]}


def test_invalid_fields_are_returned_for_correction(fields):
    # Arrange
    document = Confirmation(template_id="sample", revision=1, values={"group": "ошибка", "year": 9})

    # Act
    result = validate_fields(fields, document)

    # Assert
    assert set(result.errors) == {"group", "year"}
    assert result.values["year"] == 9
    assert result.values["comment"] is None


def test_save_rejects_extra_components(fields):
    # Arrange
    document = Confirmation(template_id="sample", revision=1, values={"extra": "Нет"})

    # Act & Assert
    with pytest.raises(ValueError, match="отсутствующие"):
        validate_fields(fields, document)
