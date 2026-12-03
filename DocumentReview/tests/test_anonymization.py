from io import BytesIO
import re

import pytest
from docx import Document

from document_review.anonymizer import anonymize, validate_replacements
from document_review.schemas import AnonymizationError
from document_review.anonymization_checker import AnonymizationChecker
from document_review.prompts import ANONYMIZATION_CHECK_PROMPT, ANONYMIZATION_PROMPT
from document_review.document_utils import paragraphs


class ExampleModel:
    def request_json(self, instruction, message, schema):
        if instruction == ANONYMIZATION_PROMPT:
            return {"items": [{"paragraph_index": 0, "original": "Петров Никита Павлович",
                               "replacement": "Соколов Антон Игоревич"}]}
        assert instruction == ANONYMIZATION_CHECK_PROMPT
        leaked = any("ИНН: 123456789012" in pair["anonymized"] for pair in message)
        return {"verdict": "leak" if leaked else "safe"}


def test_anonymization_and_check():
    """Проверяет контекстные замены и решение модели о наличии утечки."""
    source = Document()
    source.add_paragraph("Контактный телефон: +7 (900) 123-45-67")
    source.add_paragraph("Ф.И.О. (полностью) Петров Никита Павлович")
    captions = ["ИНН ", "(контактный телефон)", "Дата 23.11.2026___________", "(подпись)(расшифровка подписи)"]
    for caption in captions:
        source.add_paragraph(caption)
    source.add_table(1, 1).cell(0, 0).text = "ИНН: 123456789012"
    source.add_paragraph("Номер паспорта: 123456")
    source.add_paragraph("Сумма материальной помощи: 123456 рублей")
    stream = BytesIO()
    source.save(stream)
    original = stream.getvalue()
    stream.seek(0)
    model = ExampleModel()
    copy = anonymize(stream, model)
    result = Document(BytesIO(copy))
    assert result.paragraphs[0].text.startswith("Контактный телефон: ")
    assert result.tables[0].cell(0, 0).text.startswith("ИНН: ")
    phone = result.paragraphs[0].text.removeprefix("Контактный телефон: ")
    inn = result.tables[0].cell(0, 0).text.removeprefix("ИНН: ")
    assert phone.strip() and "79001234567" not in "".join(char for char in phone if char.isdigit())
    assert re.fullmatch(r"\d{12}", inn) and inn != "123456789012"
    name = result.paragraphs[1].text
    assert re.fullmatch(r"Ф\.И\.О\. \(полностью\) [А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+", name)
    assert not {"Петров", "Никита", "Павлович"}.intersection(name.split())
    assert [p.text for p in result.paragraphs[2:-2]] == captions
    assert re.fullmatch(r"Номер паспорта: \d{6}", result.paragraphs[-2].text)
    assert result.paragraphs[-2].text != "Номер паспорта: 123456"
    assert result.paragraphs[-1].text == "Сумма материальной помощи: 123456 рублей"
    checker = AnonymizationChecker(model)
    assert checker.check(paragraphs(original), paragraphs(copy)).safe
    result.tables[0].cell(0, 0).text = "ИНН: 123456789012"
    leaked = BytesIO()
    result.save(leaked)
    assert not checker.check(paragraphs(original), paragraphs(leaked.getvalue())).safe


def test_model_cannot_replace_amount():
    text = "Сумма материальной помощи: 150 000 рублей."
    with pytest.raises(AnonymizationError, match="сумму"):
        validate_replacements([{"paragraph_index": 0, "original": "150 000", "replacement": "250 000"}], [text])
