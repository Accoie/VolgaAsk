import re

import pytest

from document_review.anonymization.structured_fields import FIELD, field_replacement


@pytest.mark.parametrize(("text", "expected_format"), [
    ("Телефон: +7 (900) 123-45-67", r"\+7 \(\d{3}\) \d{3}-\d{2}-\d{2}"),
    ("ИНН: 123456789012", r"\d{12}"),
    ("Номер паспорта: 12 34 567890", r"\d{2} \d{2} \d{6}"),
    ("Электронная почта: sample@example.org", r"contact-[a-f0-9]+@example\.invalid"),
])
def test_field_replacement_changes_value_and_preserves_format(text, expected_format):
    # Arrange
    match = FIELD.fullmatch(text)
    assert match is not None

    # Act
    replacements = field_replacement(match, {})

    # Assert
    assert len(replacements) == 1
    original, = replacements
    assert original == text.partition(": ")[2]
    assert replacements[original] != original
    assert re.fullmatch(expected_format, replacements[original])


def test_repeated_identifier_gets_same_replacement():
    # Arrange
    first = FIELD.fullmatch("ИНН: 123456789012")
    second = FIELD.fullmatch("ИНН №123456789012")
    assert first is not None and second is not None
    known = {}

    # Act
    first_replacement = field_replacement(first, known)
    second_replacement = field_replacement(second, known)

    # Assert
    assert first_replacement == second_replacement


@pytest.mark.parametrize("text", ["Сумма: 123456 рублей", "Дата заявления: 23.11.2026", "ИНН "])
def test_structured_pattern_leaves_amounts_dates_and_empty_fields(text):
    # Arrange

    # Act
    match = FIELD.fullmatch(text)

    # Assert
    assert match is None
