import json
from unittest.mock import Mock

import pytest

from document_generator.errors import ProviderError
from document_generator.form_filling.template_selector import TemplateSelection, TemplateSelector
from document_generator.instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from template_management.template_search.search import TemplateCandidate


@pytest.fixture
def candidates():
    return [
        TemplateCandidate(id="refund", revision=3, title="Возврат средств", description="Заявление", aliases=[]),
        TemplateCandidate(id="leave", revision=1, title="Академический отпуск", description="Заявление", aliases=[]),
    ]


def test_sends_ranked_candidates_and_versioned_ids_in_one_request(candidates):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    message = "Мне нужно вернуть оплату"
    provider.request_json.return_value = {"template_id": "refund__v3", "reply": "", "document_request": message}

    # Act
    selected = TemplateSelector(template_search, provider).select_template(message)

    # Assert
    expected_choices = [candidate.published_choice() for candidate in candidates]
    assert selected == TemplateSelection("refund__v3")
    template_search.search.assert_called_once_with(message)
    provider.request_json.assert_called_once()
    instruction, context_json, schema = provider.request_json.call_args.args
    assert instruction == TEMPLATE_SELECTION_INSTRUCTION
    assert json.loads(context_json) == {
        "catalog": [choice.model_dump() for choice in expected_choices],
        "message": message,
    }
    assert schema["properties"]["template_id"]["enum"] == ["refund__v3", "leave", None]
    assert schema["required"] == ["template_id", "document_request", "reply"]
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(("request_text", "expected"), [
    ("Вернуть оплату", "код 012"),
    ("Другой запрос", ""),
    ("", ""),
])
def test_only_data_outside_exact_request_is_used(candidates, request_text, expected):
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "refund__v3", "document_request": request_text, "reply": ""}

    selection = TemplateSelector(template_search, provider).select_template("Вернуть оплату, код 012")

    assert selection.initial_data == expected


@pytest.mark.parametrize("candidate_count", [0, 1, 2])
def test_model_can_reject_all_candidates(candidates, candidate_count):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates[:candidate_count]
    provider = Mock()
    provider.request_json.return_value = {"template_id": None, "reply": "  Какой документ вам нужен?  "}

    # Act
    result = TemplateSelector(template_search, provider).select_template("Нужно другое заявление")

    # Assert
    assert result == TemplateSelection(None, reply="Какой документ вам нужен?")
    provider.request_json.assert_called_once()
    _, context_json, schema = provider.request_json.call_args.args
    assert len(json.loads(context_json)["catalog"]) == candidate_count
    assert schema["properties"]["template_id"]["enum"][-1] is None


@pytest.mark.parametrize("model_response", [
    {"template_id": "unknown", "reply": "Подтвердите выбор."},
    {"reply": "Какой документ вам нужен?"},
    {"template_id": None, "reply": "  "},
    {"template_id": None, "reply": 123},
])
def test_model_response_requires_known_template_or_clarification(candidates, model_response):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    provider.request_json.return_value = model_response

    # Act & Assert
    with pytest.raises(ProviderError):
        TemplateSelector(template_search, provider).select_template("Нужно заявление")
