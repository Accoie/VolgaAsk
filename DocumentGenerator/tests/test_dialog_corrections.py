import pytest

from document_generator.dialog.extractor import FieldExtractor, structured_correction
from document_generator.dialog.manager import DialogManager
from document_generator.dialog.session import DialogSession, DialogState
from document_generator.errors import FieldError
from document_generator.rendering.validator import FieldValidator
from document_generator.templates.database import with_constraints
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


def test_legacy_constraints_and_structured_correction():
    """Проверяет правила ФИО и ИНН на старых определениях полей."""
    name = TemplateField.model_validate(with_constraints({"key": "full_name", "type": "string"}))
    inn = TemplateField.model_validate(with_constraints({"key": "inn", "type": "string"}))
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
