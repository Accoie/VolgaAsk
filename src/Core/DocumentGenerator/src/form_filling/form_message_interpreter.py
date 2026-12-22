from llm.base import BaseLLMProvider
from pydantic import ValidationError

from ..errors import ProviderError
from ..instructions.form_filling import FORM_FILLING_INSTRUCTION
from .context import FormFillingContext
from .models import DialogDecision


class FormMessageInterpreter:
    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    def interpret_message(self, context: FormFillingContext) -> DialogDecision:
        """Получает одно решение по текущей реплике и состоянию формы."""
        model_response = self.provider.request_json(
            FORM_FILLING_INSTRUCTION, context.model_dump_json(), DialogDecision.model_json_schema()
        )
        try:
            return DialogDecision.model_validate(model_response)
        except ValidationError as error:
            raise ProviderError("Не удалось разобрать ответ модели. Пожалуйста, повторите сообщение.") from error
