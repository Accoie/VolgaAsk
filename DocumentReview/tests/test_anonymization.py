from io import BytesIO
import re

from docx import Document

from document_review.anonymizer import anonymize
from document_review.anonymization_checker import AnonymizationChecker
from document_review.prompts import ANONYMIZATION_CHECK_PROMPT, ANONYMIZATION_PROMPT
from llm.base import BaseLLMProvider


class ExampleModel(BaseLLMProvider):
    def request_json(self, instruction, message, schema):
        if instruction == ANONYMIZATION_PROMPT:
            return {"items": [
                {"paragraph_index": 0, "original": "+7 (900) 123-45-67", "replacement": "+7 (000) 555-23-45"},
                {"paragraph_index": 1, "original": "Петров Никита Павлович", "replacement": "Соколов Антон Игоревич"},
                {"paragraph_index": 6, "original": "123456789012", "replacement": "000000000001"},
                {"paragraph_index": 7, "original": "123456", "replacement": "000001"},
            ]}
        assert instruction == ANONYMIZATION_CHECK_PROMPT
        assert message[-1]["original"] == message[-1]["anonymized"] == "Сумма материальной помощи: 123456 рублей"
        return {
            "reason": "Проверка исходных реквизитов",
            "has_leak": any("ИНН: 123456789012" in pair["anonymized"] for pair in message),
            "content_changed": False,
        }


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
    assert result.paragraphs[-2].text == "Номер паспорта: 000001"
    assert result.paragraphs[-1].text == "Сумма материальной помощи: 123456 рублей"
    checker = AnonymizationChecker(model)
    assert checker.check(original, copy).safe
    result.tables[0].cell(0, 0).text = "ИНН: 123456789012"
    leaked = BytesIO()
    result.save(leaked)
    assert not checker.check(original, leaked.getvalue()).safe
