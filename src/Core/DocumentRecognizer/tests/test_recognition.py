from unittest.mock import Mock

import pytest
from document_recognizer import document_recognizer
from document_recognizer.catalog import RecognitionTemplate
from document_recognizer.document_recognizer import DocumentRecognizer
from document_recognizer.field_extraction.evidence import extract_verified_values
from document_recognizer.field_extraction.validation import validate_fields
from document_recognizer.schemas import ExtractionRequest, FieldValidationRequest, PublishedTemplate, TextBlock
from llm.exceptions import VolgatechError
from template_contracts.catalog import TemplateCandidate
from template_contracts.template_models import FieldConstraints, FieldType, TemplateField


@pytest.fixture
def catalog_search(monkeypatch):
    search = Mock()
    monkeypatch.setattr(document_recognizer.TemplateCatalogClient, "search", search)
    return search


@pytest.fixture
def template(monkeypatch, catalog_search):
    published = PublishedTemplate(id="sample", revision=3, title="Заявление")
    monkeypatch.setattr(document_recognizer, "list_published_templates", lambda: [published])
    candidate = TemplateCandidate(**published.model_dump(), description="", aliases=[])
    catalog_search.return_value = [candidate]
    return published


@pytest.fixture
def fields(monkeypatch):
    definitions = [
        TemplateField(key="group", type=FieldType.STRING, constraints=FieldConstraints(pattern=r"Г-\d+")),
        TemplateField(key="year", type=FieldType.INTEGER, constraints=FieldConstraints(min=1, max=6)),
        TemplateField(key="comment", type=FieldType.STRING, required=False),
    ]
    template = RecognitionTemplate(title="Заявление", fields=definitions)
    monkeypatch.setattr(document_recognizer, "load_template", Mock(return_value=template))
    return definitions


def test_txt_uses_same_template_and_evidence_as_photos(template, fields):
    model = Mock()
    model.request_json.side_effect = [
        {"template_id": template.id},
        {"items": [{"key": "group", "value": "Г-11", "evidence": "Г-11"}]},
    ]

    result = DocumentRecognizer(model).recognize("Заявление\nГ-11".encode(), "text/plain")

    assert result.extracted is not None
    assert result.extracted.values["group"] == "Г-11"
    assert result.extracted.source_lines["group"] == [1]


def test_recognizes_fields_of_published_revision(monkeypatch, template, fields):
    # Arrange
    block = TextBlock(text="Г-11 2 курс", confidence=0.95, corners=[(0, 0), (30, 0), (30, 20), (0, 20)])
    monkeypatch.setattr(document_recognizer, "recognize_lines", lambda _: [block])
    model = Mock()
    model.request_json.side_effect = [
        {"template_id": "sample"},
        {
            "items": [
                {"key": "group", "value": "Г-11", "evidence": "Г-11"},
                {"key": "year", "value": 2, "evidence": "2 курс"},
            ]
        },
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


@pytest.mark.parametrize("selected_id", ["manual_only", None])
def test_rejected_candidates_leave_full_catalog_for_manual_selection(
    monkeypatch, template, selected_id, catalog_search
):
    # Arrange
    monkeypatch.setattr(
        document_recognizer, "recognize_lines", lambda _: [TextBlock(text="Бланк", confidence=0.8, corners=[])]
    )
    manual_template = PublishedTemplate(id="manual_only", revision=1, title="Другой шаблон")
    monkeypatch.setattr(document_recognizer, "list_published_templates", lambda: [template, manual_template])
    model = Mock()
    model.request_json.return_value = {"template_id": selected_id}

    # Act
    result = DocumentRecognizer(model).recognize(b"photo")

    # Assert
    assert result.extracted is None
    assert result.templates == [template, manual_template]
    model.request_json.assert_called_once()
    _, context, schema = model.request_json.call_args.args
    assert context == [[{"id": template.id, "title": template.title}], "Бланк"]
    assert schema["properties"]["template_id"]["enum"] == [template.id, None]
    catalog_search.assert_called_once_with("Бланк")


def test_employee_template_replaces_initial_choice_using_original_ocr(monkeypatch, catalog_search):
    # Arrange
    initial = PublishedTemplate(id="scholarship", revision=2, title="Социальная стипендия")
    chosen = PublishedTemplate(id="aid", revision=4, title="Материальная помощь")
    text = "Прошу оказать материальную помощь в связи с оформлением социальной стипендии."
    block = TextBlock(text=text, confidence=0.9, corners=[])
    ocr = Mock(return_value=[block])
    monkeypatch.setattr(document_recognizer, "recognize_lines", ocr)
    monkeypatch.setattr(document_recognizer, "list_published_templates", lambda: [initial, chosen])
    candidate = TemplateCandidate(**initial.model_dump(), description="", aliases=[])
    catalog_search.return_value = [candidate]
    layout = ["Прошу оказать помощь в связи с {{reason}}"]
    definitions = {
        f"published/{initial.id}/{initial.revision}?include_layout=true": {
            "title": initial.title, "fields": [{"key": "scholarship_type", "type": "string"}],
        },
        f"published/{chosen.id}/{chosen.revision}?include_layout=true": {
            "title": chosen.title, "fields": [{"key": "reason", "type": "string"}], "layout": layout,
        },
    }
    monkeypatch.setattr(document_recognizer.TemplateCatalogClient, "request", Mock(side_effect=definitions.__getitem__))
    model = Mock()
    model.request_json.side_effect = [
        {"template_id": initial.id},
        {"items": []},
        {"items": [{"key": "reason", "value": "оформлением социальной стипендии", "evidence": text}]},
    ]
    recognizer = DocumentRecognizer(model)

    # Act
    first = recognizer.recognize(b"photo")
    corrected = recognizer.extract(
        ExtractionRequest(
            template_id=chosen.id, revision=chosen.revision, text="\n".join(line.text for line in first.blocks)
        )
    )

    # Assert
    assert first.extracted is not None and first.extracted.template_id == initial.id
    assert (corrected.template_id, corrected.revision) == (chosen.id, chosen.revision)
    assert corrected.values == {"reason": "оформлением социальной стипендии"}
    prompt, context, _ = model.request_json.call_args.args
    assert prompt == document_recognizer.FIELD_EXTRACTION_INSTRUCTION
    schema, ocr_text = context
    assert schema["template_title"] == chosen.title and ocr_text == text
    assert schema["layout"] == layout
    assert model.request_json.call_count == 3
    ocr.assert_called_once_with(b"photo")


def test_template_text_cannot_supply_a_missing_ocr_value(monkeypatch):
    template = RecognitionTemplate(
        title="Анкета",
        fields=[TemplateField(key="group", type=FieldType.STRING)],
        layout=["Группа {{group}} (например, Г-11)"],
    )
    monkeypatch.setattr(document_recognizer, "load_template", Mock(return_value=template))
    model = Mock()
    model.request_json.return_value = {"items": [{"key": "group", "value": "Г-11", "evidence": "Г-11"}]}

    request = ExtractionRequest(template_id="sample", revision=1, text="Группа ______")
    result = DocumentRecognizer(model).extract(request)

    assert result.values == {"group": None}
    assert result.source_lines == {}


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
    monkeypatch.setattr(document_recognizer, "recognize_lines", lambda _: [])
    model = Mock()

    # Act
    result = DocumentRecognizer(model).recognize(b"photo")

    # Assert
    assert result.templates == [template]
    assert result.notice
    model.request_json.assert_not_called()


def test_rejects_unconfirmed_or_conflicting_extractions(fields):
    # Arrange
    reply = {
        "items": [
            {"key": "group", "value": "Г-11", "evidence": "Г-11"},
            {"key": "group", "value": "Г-12", "evidence": "Г-12"},
            {"key": "comment", "value": "помощь", "evidence": "Г-11"},
            {"key": "year", "value": 1, "evidence": "12"},
            {"key": "unexpected", "value": 12, "evidence": "12"},
        ]
    }

    # Act
    values, sources = extract_verified_values(reply, fields, "Г-11 или Г-12")

    # Assert
    assert values == {"group": None}
    assert sources == {}


def test_extracts_only_choices_listed_in_template():
    # Arrange
    fields = [TemplateField(key="delivery", type=FieldType.CHOICE, options=["Самовывоз", "Почта"])]
    reply = {
        "items": [
            {"key": "delivery", "value": "Курьер", "evidence": "Доставка курьером"},
            {"key": "delivery", "value": True, "evidence": "Да"},
            {"key": "delivery", "value": "Самовывоз", "evidence": "Выбран самовывоз"},
        ]
    }

    # Act
    values, sources = extract_verified_values(reply, fields, "Доставка курьером\nДа\nВыбран самовывоз")

    # Assert
    assert values == {"delivery": "Самовывоз"}
    assert sources == {"delivery": [2]}


def test_accepts_text_from_adjacent_ocr_lines(fields):
    # Arrange
    text = "Обоснование: участие в\nнаучной  конференции"
    value = "участие в научной конференции"
    reply = {"items": [{"key": "comment", "value": value, "evidence": "Обоснование: " + value}]}

    # Act
    values, sources = extract_verified_values(reply, fields, text)

    # Assert
    assert values == {"comment": value}
    assert sources == {"comment": [0, 1]}


def test_rejects_proposal_that_skips_words_between_ocr_lines(fields):
    # Arrange
    text = "участие в\nспортивной или научной конференции"
    value = "участие в научной конференции"
    reply = {"items": [{"key": "comment", "value": value, "evidence": text}]}

    # Act
    values, sources = extract_verified_values(reply, fields, text)

    # Assert
    assert values == {}
    assert sources == {}


def test_unique_value_is_its_own_quote_when_evidence_is_omitted(fields):
    reply = {"items": [{"key": "group", "value": "Г-11"}, {"key": "year", "value": 2}]}

    values, sources = extract_verified_values(reply, fields, "Группа Г-11\nКурс 2")

    assert values == {"group": "Г-11", "year": 2}
    assert sources == {"group": [0], "year": [1]}


@pytest.mark.parametrize("text", ["Г-11\nГ-11", "Г-110", "Г-12"])
def test_missing_quote_cannot_confirm_ambiguous_partial_or_absent_value(fields, text):
    reply = {"items": [{"key": "group", "value": "Г-11"}]}

    assert extract_verified_values(reply, fields, text) == ({}, {})


@pytest.mark.parametrize("quote", ["", "Г-12"])
def test_invalid_explicit_quote_is_not_replaced_by_unique_value(fields, quote):
    reply = {"items": [{"key": "group", "value": "Г-11", "evidence": quote}]}

    assert extract_verified_values(reply, fields, "Группа Г-11") == ({}, {})


def test_choice_still_requires_explicit_quote():
    field = TemplateField(key="form", type=FieldType.CHOICE, options=["очная", "заочная"])
    reply = {"items": [{"key": "form", "value": "очная"}]}

    assert extract_verified_values(reply, [field], "Форма: очная") == ({}, {})


def test_locates_repeated_value_using_its_evidence(fields):
    # Arrange
    text = "Вариант: 2\n\nУчебный курс: 2"
    reply = {"items": [{"key": "year", "value": 2, "evidence": "Учебный курс: 2"}]}

    # Act
    values, sources = extract_verified_values(reply, fields, text)

    # Assert
    assert values == {"year": 2}
    assert sources == {"year": [2]}


def test_invalid_fields_are_returned_for_correction(fields):
    # Arrange
    document = FieldValidationRequest(template_id="sample", revision=1, values={"group": "ошибка", "year": 9})

    # Act
    result = validate_fields(fields, document)

    # Assert
    assert set(result.errors) == {"group", "year"}
    assert result.values["year"] == 9
    assert result.values["comment"] is None


def test_save_rejects_extra_components(fields):
    # Arrange
    document = FieldValidationRequest(template_id="sample", revision=1, values={"extra": "Нет"})

    # Act & Assert
    with pytest.raises(ValueError, match="отсутствующие"):
        validate_fields(fields, document)


@pytest.mark.parametrize(
    ("proposed", "quote", "source"),
    [
        ("очная", "заочная", "заочная"),
        ("заочная", "очно-заочная", "очно-заочная"),
        ("очная", "очная или заочная", "очная или заочная"),
        ("заочная", "заочная", "Форма: очно-заочная"),
    ],
)
def test_ambiguous_or_clipped_choice_is_left_for_manual_entry(proposed, quote, source):
    field = TemplateField(key="form", type=FieldType.CHOICE, options=["очная", "очно-заочная", "заочная"])
    reply = {"items": [{"key": field.key, "value": proposed, "evidence": quote}]}

    values, sources = extract_verified_values(reply, [field], source)

    assert values == {}
    assert sources == {}


@pytest.mark.parametrize("failed_dependency", ["catalog", "candidates", "model"])
def test_failed_selection_preserves_original_text_for_employee(
    monkeypatch, template, failed_dependency, catalog_search
):
    model = Mock()
    if failed_dependency == "catalog":
        monkeypatch.setattr(document_recognizer, "list_published_templates", lambda: [])
    elif failed_dependency == "candidates":
        catalog_search.return_value = []
    else:
        model.request_json.side_effect = VolgatechError("Сервис временно недоступен")

    result = DocumentRecognizer(model).recognize("Группа Г-11".encode(), "text/plain")

    assert result.extracted is None
    assert result.notice
    assert [block.text for block in result.blocks] == ["Группа Г-11"]
    assert result.templates == ([] if failed_dependency == "catalog" else [template])
    if failed_dependency != "model":
        model.request_json.assert_not_called()


@pytest.mark.parametrize("text", ["12", "-2", "\N{MINUS SIGN}2", "2.5", "2,5", "2 500"])
def test_cut_number_is_not_a_valid_ocr_quote(fields, text):
    reply = {"items": [dict(key="year", value=2, evidence="2")]}
    assert extract_verified_values(reply, fields, text) == ({}, {})


def test_partial_word_is_not_text_evidence(fields):
    reply = {"items": [dict(key="comment", value="Иван", evidence="Иванов")]}
    assert extract_verified_values(reply, fields, "Иванов") == ({}, {})


@pytest.mark.parametrize("stage", ["catalog", "search", "fields"])
def test_catalog_failure_preserves_ocr_and_available_choices(monkeypatch, template, stage, catalog_search):
    from template_contracts.errors import DocumentError

    model = Mock()
    model.request_json.return_value = {"template_id": template.id}
    failure = DocumentError("Каталог недоступен")
    if stage == "search":
        catalog_search.side_effect = failure
    else:
        method = "list_published_templates" if stage == "catalog" else "load_template"
        monkeypatch.setattr(document_recognizer, method, Mock(side_effect=failure))

    result = DocumentRecognizer(model).recognize("Группа ИВТ-21".encode(), "text/plain")

    assert result.notice == str(failure)
    assert result.blocks[0].text == "Группа ИВТ-21"
    assert result.templates == ([] if stage == "catalog" else [template])
    assert result.extracted is None
