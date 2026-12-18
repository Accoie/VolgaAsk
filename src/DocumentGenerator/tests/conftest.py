from unittest.mock import Mock
import pytest
from document_generator import DocumentGenerator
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
def renderer():
    return Mock()


@pytest.fixture
def template_selector():
    return Mock()


@pytest.fixture
def generator(template_repository, template_selector, request_json, renderer, monkeypatch):
    generator = DocumentGenerator(Mock(request_json=request_json))
    monkeypatch.setattr(generator, "template_repository", template_repository)
    monkeypatch.setattr(generator, "_template_selector", template_selector)
    monkeypatch.setattr(generator, "_renderer", renderer)
    return generator


@pytest.fixture
def session():
    return DialogSession(state=DialogState.COLLECTING_DATA, template_id="form", message="Укажи ФИО.")
