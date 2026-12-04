import pytest

from document_generator.dialog.extractor import FieldExtractor, structured_correction
from document_generator.dialog.manager import DialogManager
from document_generator.dialog.session import DialogSession, DialogState
from document_generator.errors import FieldError
from document_generator.rendering.validator import FieldValidator
from document_generator.templates.schemas import DocumentTemplate, TemplateField


def test_partial_correction_restore_and_cancel():
    """Проверяет частичную правку и восстановление из сохранённого диалога."""
    template = DocumentTemplate(id="form", title="Заявление", description="Бланк",
                                fields=[{"key": "person", "label": "Полное имя", "type": "string"}])

    class Registry:
        def get(self, key):
            return template

    class Provider:
        def request_json(self, instruction, message, schema):
            assert "Иванов Иван Сергеевич" in instruction
            assert "Данные показаны" in instruction
            return {"edits": [{"key": "person", "action": "replace", "old": "Иван", "value": "Пётр"}]}

    manager = DialogManager(Registry(), None, FieldExtractor(Provider()), None)
    session = DialogSession(state=DialogState.GENERATED, template_id="form",
                            values={"person": "Иванов Иван Сергеевич"})
    manager.revise(session, "Поменяй только имя на Пётр")
    assert session.values["person"] == "Иванов Пётр Сергеевич"
    manager.handle(session, "Оставь как есть")
    assert session.values["person"] == "Иванов Пётр Сергеевич"
    manager.handle(session, "Верни предыдущее значение")
    assert session.values["person"] == "Иванов Иван Сергеевич"
    manager.handle(session, "Поменяй только имя на Пётр")
    manager.handle(session, "Оставь как было")
    assert session.values["person"] == "Иванов Иван Сергеевич"
    manager.handle(session, "Отмени оформление")
    assert session.state == DialogState.CANCELLED
    assert not (session.values or session.recent_messages or session.changes)


def test_configured_constraints_and_structured_correction():
    """Проверяет работу правил, заданных в настройках компонентов."""
    name = TemplateField.model_validate({
        "key": "full_name",
        "type": "string",
        "constraints": {"pattern": r"(?P<фамилия>[^\W\d_]+) +(?P<имя>[^\W\d_]+)(?: +(?P<отчество>[^\W\d_]+))?"},
    })
    inn = TemplateField.model_validate({
        "key": "inn",
        "type": "string",
        "constraints": {"pattern": r"[0-9]{12}"},
    })
    values = {"full_name": "Иванов Иван Сергеевич"}
    assert structured_correction([name], values, "Поменяй только имя на Пётр") == {
        "full_name": "Иванов Пётр Сергеевич"}
    assert structured_correction([name], values, "Поменяй фамилию на Петров") == {
        "full_name": "Петров Иван Сергеевич"}
    assert not structured_correction([name], values, "Поменяй имя на Пётр Павел")
    assert FieldValidator.validate(inn, "012345678901") == "012345678901"
    with pytest.raises(FieldError):
        FieldValidator.validate(inn, "12345")
    with pytest.raises(FieldError):
        FieldValidator.validate(name, "Иванов")


def test_short_answer_advances_to_review_without_model():
    """Проверяет переход после однозначного текстового ответа."""
    template = DocumentTemplate(id="form", title="Заявление", description="Бланк",
                                fields=[{"key": "attachment", "label": "Приложение", "type": "string"}])

    class Registry:
        def get(self, key):
            return template

    manager = DialogManager(Registry(), None, FieldExtractor(None), None)
    session = DialogSession(state=DialogState.COLLECTING_DATA, template_id="form")
    manager.handle(session, "Справка")
    assert session.state == DialogState.REVIEW
    assert session.values == {"attachment": "Справка"}


@pytest.mark.parametrize("with_details", [False, True])
def test_document_request_is_not_a_field_value(with_details):
    """Сохраняет данные из первой реплики и запрашивает пропущенное поле."""
    template = DocumentTemplate(
        id="form", title="Заявление о переводе", description="Бланк",
        fields=[
            {"key": "basis", "label": "Основание", "type": "string", "question": "Укажи основание."},
            {"key": "attachment", "label": "Приложение", "type": "string", "question": "Укажи приложение."},
        ],
    )
    request = "хочу перевестись"

    class Registry:
        def get(self, key):
            return template

    class Provider:
        def request_json(self, instruction, message, schema):
            return {
                "document_request": request,
                "fields": {"basis": request, "attachment": "Справка №42"},
            }

    manager = DialogManager(Registry(), None, FieldExtractor(Provider()), None)
    message = request + ", приложение: Справка №42" if with_details else request
    session = DialogSession(state=DialogState.TEMPLATE_SUGGESTED, template_id="form", initial_messages=[message])
    manager.confirm_template(session, accepted=True)
    assert session.values == ({"attachment": "Справка №42"} if with_details else {})
    assert session.state == DialogState.COLLECTING_DATA
    assert "Укажи основание." in session.message
