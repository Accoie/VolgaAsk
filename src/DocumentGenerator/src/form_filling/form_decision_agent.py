import json
from datetime import date

from llm.base import BaseLLMProvider
from pydantic import ValidationError

from template_management.template_models import DocumentTemplate
from ..errors import ProviderError
from ..prompts.form_filling import DIALOG_INSTRUCTION
from .messages import INVALID_MODEL_RESPONSE
from .models import DialogDecision, DialogSession


class FormDecisionAgent:
    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    def decide(self, template: DocumentTemplate, session: DialogSession, message: str) -> DialogDecision:
        """Получает одно решение по текущей реплике и состоянию формы."""
        context = {
            "document": template.title,
            "state": session.state,
            "today": date.today().isoformat(),
            "fields": [field.model_dump() for field in template.fields],
            "values": session.values,
            "missing": [field.key for field in template.fields if field.required and field.key not in session.values],
            "current_question": session.message,
            "recent_messages": session.recent_messages,
            "initial_messages": session.initial_messages,
            "changes": session.changes[-1:],
            "message": message,
        }
        raw = self.provider.request_json(DIALOG_INSTRUCTION, json.dumps(context, ensure_ascii=False),
                                         DialogDecision.model_json_schema())
        try:
            return DialogDecision.model_validate(raw)
        except ValidationError as error:
            raise ProviderError(INVALID_MODEL_RESPONSE) from error
