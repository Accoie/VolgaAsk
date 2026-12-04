import json

from llm.base import BaseLLMProvider
from pydantic import ValidationError

from ..errors import ProviderError
from ..templates.schemas import DocumentTemplate
from .schemas import DialogDecision
from .session import DialogSession


INSTRUCTION = """Помоги заполнить документ. Определи одно действие по последней реплике.
accept_template — явное согласие заполнить предложенный шаблон. При отказе от шаблона или
отмене оформления выбери cancel. При согласии дословно выдели в document_request просьбу
оформить документ из initial_messages. Только остальные фрагменты первой реплики могут
содержать данные. Само желание оформить документ не является основанием обращения.
update — записать явно сообщённые данные. Копируй значения дословно из последней реплики.
Короткий ответ относится к текущему вопросу. Список ответов сопоставляй с полями по смыслу
и порядку. Пропущенные значения не придумывай. updates заменяет поле целиком.
Для частичной правки верни replacements: old — точный фрагмент текущего значения,
new — точная цитата из реплики. При частичной правке updates обязательно пуст для этого ключа.
Например, при values={"applicant":"Сомов Олег Ильич"} и реплике «исправь только имя на Павел»
верни ровно {"action":"update","updates":{},"replacements":[{"key":"applicant","old":"Олег","new":"Павел"}],
"restore_fields":[],"reply":""}. Пустой словарь {} допустим и обязателен для такой правки.
Пользуйся только ключами полей из контекста. Не указывай одно поле в нескольких операциях.
Нельзя записать одно имя поверх полного ФИО или самостоятельно собрать полное ФИО в updates.
restore — вернуть прежние значения: укажи ключи в restore_fields либо [] для отмены
последнего изменения целиком. «Оставь как есть» сохраняет текущие данные.
generate — только явное подтверждение создания файла после показа актуальной сводки.
Согласие с поправкой означает update. При сомнении или вопросе выбери reply и дай
краткое пояснение или задай уточняющий вопрос. Не объявляй о создании документа.
Для остальных действий reply оставь пустым. Если у следующего незаполненного поля нет
готового вопроса, в question_key укажи его ключ, а в question — короткий вопрос по нему.
Неиспользуемые коллекции оставляй пустыми."""


class DialogAgent:
    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    def decide(self, template: DocumentTemplate, session: DialogSession, message: str) -> DialogDecision:
        """Получает одно решение по текущей реплике и состоянию формы."""
        context = {
            "document": template.title,
            "state": session.state,
            "fields": [field.model_dump() for field in template.fields],
            "values": session.values,
            "missing": [field.key for field in template.fields if field.required and field.key not in session.values],
            "current_question": session.message,
            "recent_messages": session.recent_messages,
            "initial_messages": session.initial_messages,
            "changes": session.changes[-1:],
            "message": message,
        }
        raw = self.provider.request_json(INSTRUCTION, json.dumps(context, ensure_ascii=False),
                                         DialogDecision.model_json_schema())
        try:
            return DialogDecision.model_validate(raw)
        except ValidationError as error:
            raise ProviderError("Не удалось разобрать ответ модели. Повтори сообщение.") from error
