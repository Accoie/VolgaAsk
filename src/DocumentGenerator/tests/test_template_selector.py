import json
from unittest.mock import Mock

import pytest

from document_generator.errors import ProviderError
from document_generator.form_filling.template_selector import TemplateSelection, TemplateSelector
from document_generator.instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from template_contracts.catalog import TemplateCandidate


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
    provider.request_json.return_value = {"template_id": "refund__v3", "reply": ""}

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
    assert schema["required"] == ["template_id", "reply", "candidates"]
    assert schema["additionalProperties"] is False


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


def test_exact_published_title_does_not_require_model(candidates):
    search = Mock()
    search.search.return_value = candidates
    provider = Mock()

    result = TemplateSelector(search, provider).select_template("возврат средств")

    assert result.template_id == "refund__v3"
    provider.request_json.assert_not_called()


def test_choice_keeps_offered_revision_without_new_search(candidates):
    search = Mock()
    provider = Mock()
    search.search.return_value = candidates
    provider.request_json.return_value = {
        "template_id": None, "reply": "Какой документ?", "candidates": ["refund__v3", "leave", "unknown"]
    }
    selector = TemplateSelector(search, provider)

    offered = selector.select_template("Заявление")
    selected = selector.select_template("Возврат средств", list(offered.candidates))

    assert selected.template_id == "refund__v3"
    assert len(offered.candidates) == 2
    search.search.assert_called_once()
    provider.request_json.assert_called_once()
