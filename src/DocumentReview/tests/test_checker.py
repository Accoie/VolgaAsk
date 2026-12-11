from unittest.mock import Mock

import pytest

from document_review.anonymization.anonymization_checker import AnonymizationChecker
from document_review.instructions.anonymization_check import ANONYMIZATION_CHECK_INSTRUCTION
from llm.volgatech import VolgatechInvalidResponse


@pytest.mark.parametrize("verdict", ["safe", "leak", "content_changed", "uncertain"])
def test_checker_uses_model_verdict_for_paragraph_pairs(verdict):
    # Arrange
    model = Mock()
    model.request_json.return_value = {"verdict": verdict}
    before = ["ИНН: 123456789012", "Сумма: 150 000 рублей"]
    after = ["ИНН: 987654321098", "Сумма: 150 000 рублей"]
    if verdict == "leak":
        after[0] = before[0]

    # Act
    result = AnonymizationChecker(model).check(before, after)

    # Assert
    assert result.verdict == verdict
    assert result.safe is (verdict == "safe")
    model.request_json.assert_called_once()
    prompt, pairs, _ = model.request_json.call_args.args
    assert prompt == ANONYMIZATION_CHECK_INSTRUCTION
    assert pairs == [{"original": original, "anonymized": copy}
                     for original, copy in zip(before, after, strict=True)]


def test_checker_detects_unchanged_contact_before_calling_model():
    # Arrange
    model = Mock()
    before = ["Телефон: +7 (900) 123-45-67"]
    after = ["Телефон: +7 900 123 45 67"]

    # Act
    result = AnonymizationChecker(model).check(before, after)

    # Assert
    assert not result.safe
    assert result.verdict == "leak"
    model.request_json.assert_not_called()


def test_checker_retries_invalid_json():
    # Arrange
    model = Mock()
    model.request_json.side_effect = [VolgatechInvalidResponse("Неверный JSON"), {"verdict": "safe"}]

    # Act
    result = AnonymizationChecker(model).check(["Петров Пётр"], ["Соколов Антон"])

    # Assert
    assert result.safe
    assert model.request_json.call_count == 2
