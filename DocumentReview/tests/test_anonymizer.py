from io import BytesIO
from unittest.mock import Mock

import pytest
from docx import Document

from document_review.anonymizer import Anonymizer, validate_replacements
from document_review.document_utils import paragraphs
from document_review.prompts import ANONYMIZATION_PROMPT
from document_review.schemas import AnonymizationError


def test_anonymize_replaces_free_text_and_preserves_surrounding_text(tmp_path, name_replacement):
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
    model = Mock()
    model.request_json.return_value = name_replacement
    anonymizer = Anonymizer(model)

    # Act
    with source.open("rb") as stream:
        result = anonymizer.anonymize(BytesIO(stream.read()))

    # Assert
    assert paragraphs(result) == [
        "Заявитель: Соколов Антон",
        "Дата 23.11.2026___________",
        "(подпись)(расшифровка подписи)",
        "Сумма материальной помощи: 123456 рублей",
    ]
    assert paragraphs(source.read_bytes())[0] == "Заявитель: Петров Пётр"
    assert Document(BytesIO(result)).paragraphs[0].runs[1].bold
    model.request_json.assert_called_once()
    assert model.request_json.call_args.args[0] == ANONYMIZATION_PROMPT


def test_anonymize_replaces_structured_fields_without_model(tmp_path):
    # Arrange
    document = Document()
    document.add_paragraph("Контактный телефон: +7 (900) 123-45-67")
    document.add_table(1, 1).cell(0, 0).text = "ИНН: 123456789012"
    document.add_paragraph("Номер паспорта: 123456")
    source = tmp_path / "fields.docx"
    document.save(source)
    model = Mock()
    anonymizer = Anonymizer(model)

    # Act
    copy = anonymizer.anonymize(BytesIO(source.read_bytes()))

    # Assert
    result = Document(BytesIO(copy))
    assert result.paragraphs[0].text.startswith("Контактный телефон: +7 (")
    assert result.paragraphs[0].text != document.paragraphs[0].text
    assert result.paragraphs[1].text.startswith("Номер паспорта: ")
    assert result.paragraphs[1].text != document.paragraphs[1].text
    assert result.tables[0].cell(0, 0).text.startswith("ИНН: ")
    assert result.tables[0].cell(0, 0).text != document.tables[0].cell(0, 0).text
    model.request_json.assert_not_called()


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


def test_validate_replacements_rejects_overlapping_fragments():
    # Arrange
    items = [
        {"paragraph_index": 0, "original": "Петров Пётр", "replacement": "Соколов Антон"},
        {"paragraph_index": 0, "original": "Пётр", "replacement": "Антон"},
    ]

    # Act & Assert
    with pytest.raises(AnonymizationError, match="пересекаются"):
        validate_replacements(items, ["Петров Пётр"])
