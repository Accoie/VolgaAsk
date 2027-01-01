from unittest.mock import Mock

import pytest
from document_generator import DocumentGenerator
from document_generator.form_filling.models import DialogSession, DialogState
from document_generator.instructions.form_replies import FIELD_FEEDBACK
from llm.exceptions import VolgatechError
from template_contracts.template_models import DocumentTemplate


@pytest.fixture
def template():
    return DocumentTemplate.model_validate(
        {
            "id": "form",
            "title": "Анкета",
            "description": "Бланк",
            "fields": [
                {
                    "key": "person",
                    "profile_key": "full_name",
                    "label": "ФИО",
                    "type": "string",
                    "description": "Укажи ФИО.",
                },
                {
                    "key": "code",
                    "profile_key": "room_number",
                    "label": "Код",
                    "type": "string",
                    "description": "Укажи код.",
                    "constraints": {"pattern": "[0-9]{3}"},
                },
            ],
        }
    )


@pytest.fixture
def aid_template():
    return DocumentTemplate.model_validate(
        {
            "id": "aid",
            "title": "Заявление на материальную помощь",
            "description": "Материальная помощь",
            "fields": [
                {"key": "person", "profile_key": "full_name", "label": "ФИО", "type": "string"},
                {"key": "reason", "label": "Причина обращения", "type": "string"},
            ],
        }
    )


@pytest.fixture
def aid_session(aid_template, template_catalog_client):
    template_catalog_client.get_template_metadata.return_value = aid_template
    template_catalog_client.get_template.return_value = aid_template
    return DialogSession(
        state=DialogState.GENERATED,
        template_id=aid_template.id,
        values={"person": "Тестов Иван Иванович", "reason": "оплата лечения"},
        profile_keys=["person"],
    )


@pytest.fixture
def template_catalog_client(template):
    template_catalog_client = Mock()
    template_catalog_client.get_template_metadata.return_value = template
    template_catalog_client.get_template.return_value = template
    return template_catalog_client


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
def generator(template_catalog_client, template_selector, model, renderer, monkeypatch):
    monkeypatch.setenv("TEMPLATE_URL", "http://templates.test")
    generator = DocumentGenerator(model)
    monkeypatch.setattr(generator, "template_catalog_client", template_catalog_client)
    monkeypatch.setattr(generator, "_template_selector", template_selector)
    monkeypatch.setattr(generator, "_renderer", renderer)
    return generator


@pytest.fixture
def session():
    return DialogSession(state=DialogState.COLLECTING_DATA, template_id="form", message="Укажи ФИО.")
