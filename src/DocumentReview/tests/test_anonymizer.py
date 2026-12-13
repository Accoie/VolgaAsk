from io import BytesIO
from unittest.mock import AsyncMock, Mock

import pytest
from docx import Document

from document_review.anonymization.anonymizer import Anonymizer
from document_review.anonymization.replacements import validate_replacements
from document_review.docx_input.text_extraction import extract_text
from document_review.instructions.personal_data import PERSONAL_DATA_INSTRUCTION
from document_review.schemas import AnonymizationError, REPLACEMENTS_RESPONSE_SCHEMA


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
    result = await anonymizer.anonymize(extract_text(BytesIO(source.read_bytes())))

    # Assert
    assert result == [
        "Заявитель: Соколов Антон",
        "Дата 23.11.2026___________",
        "(подпись)(расшифровка подписи)",
        "Сумма материальной помощи: 123456 рублей",
    ]
    assert extract_text(BytesIO(source.read_bytes()))[0] == "Заявитель: Петров Пётр"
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
    copy = await Anonymizer(model).anonymize(extract_text(BytesIO(applicant_docx.read_bytes())))

    # Assert
    assert copy == ["Заявитель: Соколов Антон"]
    assert model.request_json_async.await_count == 2
    first_request, retry_request = model.request_json_async.await_args_list
    assert first_request.args[1] == retry_request.args[1]
    retry_prompt = retry_request.args[0]
    assert "В абзаце 0 замена совпала" in retry_prompt


@pytest.mark.asyncio
async def test_model_receives_all_paragraphs_and_replaces_labelled_and_unlabelled_data():
    # Arrange
    paragraphs = ["Контактный телефон: +7 (900) 000-00-01", "ИНН: 123456789012", "", "Петров Пётр", "Сумма: 15000 рублей"]
    replacements = {"items": [
        {"paragraph_index": 0, "original": "+7 (900) 000-00-01", "replacement": "+7 (900) 000-00-02"},
        {"paragraph_index": 1, "original": "123456789012", "replacement": "987654321098"},
        {"paragraph_index": 3, "original": "Петров Пётр", "replacement": "Соколов Антон"},
    ]}
    model = Mock(request_json_async=AsyncMock(return_value=replacements))

    # Act
    result = await Anonymizer(model).anonymize(paragraphs)

    # Assert
    model.request_json_async.assert_awaited_once_with(
        PERSONAL_DATA_INSTRUCTION,
        [{"paragraph_index": index, "text": text} for index, text in enumerate(paragraphs)],
        REPLACEMENTS_RESPONSE_SCHEMA,
    )
    assert result == [
        "Контактный телефон: +7 (900) 000-00-02", "ИНН: 987654321098", "", "Соколов Антон", "Сумма: 15000 рублей",
    ]


@pytest.mark.asyncio
async def test_anonymizer_accepts_document_at_character_limit():
    # Arrange
    paragraphs = ["а" * 4999, "б" * 5000]
    model = Mock(request_json_async=AsyncMock(return_value={"items": []}))

    # Act
    result = await Anonymizer(model).anonymize(paragraphs)

    # Assert
    assert result == paragraphs
    model.request_json_async.assert_awaited_once()


@pytest.mark.asyncio
async def test_anonymizer_rejects_empty_text():
    # Arrange
    model = Mock(request_json_async=AsyncMock())

    # Act & Assert
    with pytest.raises(ValueError, match="нет доступного текста"):
        await Anonymizer(model).anonymize(["", "  "])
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
