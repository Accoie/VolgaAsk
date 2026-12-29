import pytest
from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from template_contracts.literal_text import matches_evidence
from template_contracts.template_models import DocumentTemplate, FieldConstraints, FieldType, TemplateField


@pytest.fixture
def form():
    return DocumentTemplate(
        id="application",
        title="Заявление",
        description="Тестовый бланк",
        fields=[
            TemplateField(key="course", type=FieldType.INTEGER, constraints=FieldConstraints(min=1, max=6)),
            TemplateField(key="date", type=FieldType.DATE),
            TemplateField(key="comment", type=FieldType.STRING, required=False),
        ],
    )


@pytest.mark.parametrize("course", [1, 6])
def test_docx_formats_valid_boundary_values_and_clears_optional_fields(form, course):
    values = {"course": course, "date": "2024-02-29"}

    substitutions = FieldValidator.prepare_docx_substitutions(form, values)

    assert substitutions == {"course": str(course), "date": "29.02.2024", "comment": ""}


@pytest.mark.parametrize(
    "values",
    [
        {"course": 1},
        {"course": True, "date": "2024-02-29"},
        {"course": 0, "date": "2024-02-29"},
        {"course": 7, "date": "2024-02-29"},
        {"course": 2, "date": "2025-02-29"},
        {"course": 2, "date": "2024-02-29", "unknown": "Лишнее поле"},
        {"course": 2, "date": "2024-02-29", "comment": "текст\x00ещё"},
    ],
    ids=["required", "boolean", "below", "above", "invalid-date", "extra-field", "control-character"],
)
def test_invalid_values_cannot_reach_the_docx(form, values):
    with pytest.raises(FieldError):
        FieldValidator.prepare_docx_substitutions(form, values)


@pytest.mark.parametrize(
    ("source", "quote", "value", "valid"),
    [
        ("Курс 2", "2", 2, True),
        ("Курс 12", "2", 2, False),
        ("Цена 2\N{NARROW NO-BREAK SPACE}500", "2", 2, False),
        ("Дата 02.03.2027", "02", 2, False),
        ("Баланс \N{MINUS SIGN}2", "2", 2, False),
        ("Баланс \N{MINUS SIGN}2", "\N{MINUS SIGN}2", -2, True),
        ("Вес 2,5", "2", 2, False),
        ("Курс 2", "Курс 2", True, False),
    ],
)
def test_numeric_evidence_preserves_complete_value(form, source, quote, value, valid):
    assert matches_evidence(form.fields[0], value, quote, source) is valid


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("2024-02-29", True),
        ("01.03.2024", False),
        ("29.02.2023", False),
    ],
)
def test_date_evidence_allows_only_equivalent_calendar_dates(form, value, valid):
    source = "Дата выдачи 29.02.2024"
    assert matches_evidence(form.fields[1], value, "29.02.2024", source) is valid
