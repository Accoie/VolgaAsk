import pytest

from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from template_contracts.template_models import DocumentTemplate, TemplateField, FieldType


@pytest.fixture
def form():
    return DocumentTemplate(
        id="application", title="Заявление", description="Тестовый бланк",
        fields=[
            TemplateField(key="course", type=FieldType.INTEGER, constraints={"min": 1, "max": 6}),
            TemplateField(key="date", type=FieldType.DATE),
            TemplateField(key="comment", type=FieldType.STRING, required=False),
        ],
    )


@pytest.mark.parametrize("course", [1, 6])
def test_docx_formats_valid_boundary_values_and_clears_optional_fields(form, course):
    values = {"course": course, "date": "2024-02-29"}

    substitutions = FieldValidator.prepare_docx_substitutions(form, values)

    assert substitutions == {"course": str(course), "date": "29.02.2024", "comment": ""}


@pytest.mark.parametrize("values", [
    {"course": 1},
    {"course": True, "date": "2024-02-29"},
    {"course": 0, "date": "2024-02-29"},
    {"course": 7, "date": "2024-02-29"},
    {"course": 2, "date": "2025-02-29"},
    {"course": 2, "date": "2024-02-29", "unknown": "Лишнее поле"},
    {"course": 2, "date": "2024-02-29", "comment": "текст\x00ещё"},
], ids=["required", "boolean", "below", "above", "invalid-date", "extra-field", "control-character"])
def test_invalid_values_cannot_reach_the_docx(form, values):
    with pytest.raises(FieldError):
        FieldValidator.prepare_docx_substitutions(form, values)
