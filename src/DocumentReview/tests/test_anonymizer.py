from io import BytesIO
from unittest.mock import AsyncMock, Mock

import pytest
from docx import Document

from document_review.anonymization.anonymizer import Anonymizer
from document_review.anonymization.replacements import validate_replacements
from document_review.docx_input.text_extraction import extract_text
from document_review.instructions.personal_data import PERSONAL_DATA_INSTRUCTION
from document_review.schemas import AnonymizationError


@pytest.mark.asyncio
async def test_anonymize_returns_new_list_and_preserves_empty_paragraphs(name_replacement):
    # Arrange
    before = ["Заявитель: Петров Пётр", "", "Сумма: 15000 рублей"]
    model = Mock(request_json_async=AsyncMock())
    model.request_json_async.return_value = name_replacement

    # Act
    after = await Anonymizer(model).anonymize(before)

    # Assert
    assert before[0] == "Заявитель: Петров Пётр"
    assert after == ["Заявитель: Соколов Антон", "", "Сумма: 15000 рублей"]


@pytest.mark.asyncio
async def test_component_replacements_leave_free_text_for_model(tmp_path):
    # Arrange
    document = Document()
    paragraph = document.add_paragraph()
    label = "{urn:volgaask:component:v1}label"
    paragraph.add_run("Иванов Иван Иванович")._r.t_lst[0].set(label, "ФИО полностью")
    paragraph.add_run(" обратился к Петрову")
    document.add_table(1, 1).cell(0, 0).paragraphs[0].add_run("123456789012")._r.t_lst[0].set(label, "ИНН")
    source = tmp_path / "components.docx"
    document.save(source)
    model = Mock(request_json_async=AsyncMock())
    model.request_json_async.return_value = {"items": [
        {"paragraph_index": 0, "original": "Петрову", "replacement": "Соколову"},
    ]}

    # Act
    original = extract_text(BytesIO(source.read_bytes()))
    copy = await Anonymizer(model).anonymize(original.paragraphs, components=original.components)

    # Assert
    assert model.request_json_async.call_args.args[1] == [{"paragraph_index": 0, "text": " обратился к Петрову"}]
    name, inn = copy
    assert name.endswith(" обратился к Соколову")
    assert "Иван" not in name
    assert inn.isdecimal() and len(inn) == 12 and inn != "123456789012"
    assert extract_text(BytesIO(source.read_bytes())).paragraphs[0].startswith("Иванов Иван Иванович")


@pytest.mark.asyncio
async def test_component_marked_as_passport_preserves_financial_amount():
    # Arrange
    document = Document()
    paragraph = document.add_paragraph("Сумма: ")
    paragraph.add_run("150000")._r.t_lst[0].set("{urn:volgaask:component:v1}label", "Паспорт")
    paragraph.add_run(" рублей")
    stream = BytesIO()
    document.save(stream)
    model = Mock(request_json_async=AsyncMock())
    model.request_json_async.return_value = {"items": []}

    # Act
    original = extract_text(stream)
    copy = await Anonymizer(model).anonymize(original.paragraphs, components=original.components)

    # Assert
    assert copy == ["Сумма: 150000 рублей"]
    model.request_json_async.assert_awaited_once()


@pytest.mark.asyncio
async def test_anonymize_replaces_free_text_and_preserves_surrounding_text(tmp_path, name_replacement):
    # Arrange
    document = Document()
    applicant = document.add_paragraph("Заявитель: ")
    applicant.add_run("Петров").bold = True
    applicant.add_run(" Пётр")
    document.add_paragraph("Дата 23.11.2026___________")
    document.add_paragraph("(подпись)(расшифровка подписи)")
    document.add_paragraph("Сумма материальной помощи: 123456 рублей")
    source = tmp_path / "application.docx"
    document.save(source)
    model = Mock(request_json_async=AsyncMock())
    model.request_json_async.return_value = name_replacement
    anonymizer = Anonymizer(model)

    # Act
    with source.open("rb") as stream:
        result = await anonymizer.anonymize(extract_text(stream).paragraphs)

    # Assert
    assert result == [
        "Заявитель: Соколов Антон",
        "Дата 23.11.2026___________",
        "(подпись)(расшифровка подписи)",
        "Сумма материальной помощи: 123456 рублей",
    ]
    assert extract_text(BytesIO(source.read_bytes())).paragraphs[0] == "Заявитель: Петров Пётр"
    assert Document(source).paragraphs[0].runs[1].bold
    model.request_json_async.assert_awaited_once()
    assert model.request_json_async.call_args.args[0] == PERSONAL_DATA_INSTRUCTION


@pytest.mark.asyncio
async def test_anonymizer_explains_rejected_replacement_on_retry(applicant_docx, name_replacement):
    # Arrange
    model = Mock(request_json_async=AsyncMock())
    invalid = {"items": [{"paragraph_index": 0, "original": "Петров", "replacement": "Петров"}]}
    model.request_json_async.side_effect = [invalid, name_replacement]

    # Act
    copy = await Anonymizer(model).anonymize(extract_text(BytesIO(applicant_docx.read_bytes())).paragraphs)

    # Assert
    assert copy == ["Заявитель: Соколов Антон"]
    retry_prompt = model.request_json_async.call_args.args[0]
    assert "В абзаце 0 замена совпала" in retry_prompt


@pytest.mark.asyncio
async def test_anonymize_replaces_structured_fields_without_model(tmp_path):
    # Arrange
    document = Document()
    document.add_paragraph("Контактный телефон: +7 (900) 123-45-67")
    document.add_table(1, 1).cell(0, 0).text = "ИНН: 123456789012"
    document.add_paragraph("Номер паспорта: 123456")
    source = tmp_path / "fields.docx"
    document.save(source)
    model = Mock(request_json_async=AsyncMock())
    anonymizer = Anonymizer(model)

    # Act
    original = extract_text(BytesIO(source.read_bytes())).paragraphs
    copy = await anonymizer.anonymize(original)

    # Assert
    assert copy[0].startswith("Контактный телефон: +7 (")
    assert copy[1].startswith("ИНН: ")
    assert copy[2].startswith("Номер паспорта: ")
    assert all(value != replacement for value, replacement in zip(original, copy, strict=True))
    model.request_json_async.assert_not_awaited()


@pytest.mark.parametrize(("text", "amount"), [
    ("Сумма материальной помощи: 150 000 рублей.", "150 000"),
    ("Процентная ставка: 10%.", "10"),
])
def test_validate_replacements_rejects_financial_changes(text, amount):
    # Arrange
    items = [{"paragraph_index": 0, "original": amount, "replacement": "250"}]

    # Act & Assert
    with pytest.raises(AnonymizationError, match="сумму или ставку"):
        validate_replacements(items, [text])


@pytest.mark.parametrize(("index", "fragment"), [(1, "Петров"), (0, "Иванов"), (0, "Пётр")])
def test_validate_replacements_rejects_wrong_index_or_ambiguous_fragment(index, fragment):
    # Arrange
    items = [{"paragraph_index": index, "original": fragment, "replacement": "Антон"}]

    # Act & Assert
    with pytest.raises(ValueError):
        validate_replacements(items, ["Петров Пётр, Пётр"])


def test_validate_replacements_locates_unique_quote_with_misnumbered_paragraph():
    # Arrange
    paragraphs = ["Заявление", "От заявителя Петрова А.А."]
    items = [{"paragraph_index": 0, "original": "Петрова А.А.", "replacement": "Сомова И.И."}]

    # Act
    replacements = validate_replacements(items, paragraphs)

    # Assert
    assert replacements == [{}, {"Петрова А.А.": "Сомова И.И."}]


def test_validate_replacements_rejects_misnumbered_quote_found_in_multiple_paragraphs():
    # Arrange
    paragraphs = ["Заявление", "Студент Петров", "Подпись: Петров"]
    items = [{"paragraph_index": 0, "original": "Петров", "replacement": "Сомов"}]

    # Act & Assert
    with pytest.raises(ValueError):
        validate_replacements(items, paragraphs)


def test_validate_replacements_rejects_overlapping_fragments():
    # Arrange
    items = [
        {"paragraph_index": 0, "original": "Петров Пётр", "replacement": "Соколов Антон"},
        {"paragraph_index": 0, "original": "Пётр", "replacement": "Антон"},
    ]

    # Act & Assert
    with pytest.raises(AnonymizationError, match="пересекаются"):
        validate_replacements(items, ["Петров Пётр"])
