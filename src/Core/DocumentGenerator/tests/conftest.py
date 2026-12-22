from unittest.mock import Mock
import pytest
from document_generator import DocumentGenerator
from document_generator.instructions.form_replies import FIELD_FEEDBACK
from llm.volgatech import VolgatechError
from document_generator.form_filling.models import DialogSession, DialogState
from template_contracts.template_models import DocumentTemplate


@pytest.fixture
def template():
    return DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [{"key": "person", "profile_key": "full_name", "label": "ФИО", "type": "string", "question": "Укажи ФИО."},
                   {"key": "code", "profile_key": "room_number", "label": "Код", "type": "string", "question": "Укажи код.", "constraints": {"pattern": "[0-9]{3}"}}],
    })


@pytest.fixture
def template_repository(template):
    template_repository = Mock()
    template_repository.get_metadata.return_value = template
    template_repository.get.return_value = template
    return template_repository


@pytest.fixture
def request_json():
    return Mock()


@pytest.fixture
def feedback():
    return Mock(side_effect=VolgatechError("Сервис недоступен"))


@pytest.fixture
def model(request_json, feedback):
    provider = Mock()

    def respond(instruction, context, schema):
        handler = feedback if instruction == FIELD_FEEDBACK else request_json
        return handler(instruction, context, schema)

    provider.request_json.side_effect = respond
    return provider


@pytest.fixture
def renderer():
    return Mock()


@pytest.fixture
def template_selector():
    return Mock()


@pytest.fixture
def generator(template_repository, template_selector, model, renderer, monkeypatch):
    generator = DocumentGenerator(model)
    monkeypatch.setattr(generator, "template_repository", template_repository)
    monkeypatch.setattr(generator, "_template_selector", template_selector)
    monkeypatch.setattr(generator, "_renderer", renderer)
    return generator


@pytest.fixture
def session():
    return DialogSession(state=DialogState.COLLECTING_DATA, template_id="form", message="Укажи ФИО.")
