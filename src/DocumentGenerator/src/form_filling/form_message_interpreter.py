from llm.base import BaseLLMProvider
from pydantic import ValidationError

from ..errors import ProviderError
from ..prompts.form_filling import DIALOG_INSTRUCTION
from .context import FormFillingContext
from .messages import INVALID_MODEL_RESPONSE
from .models import DialogDecision


class FormMessageInterpreter:
    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    def interpret_message(self, context: FormFillingContext) -> DialogDecision:
        """Получает одно решение по текущей реплике и состоянию формы."""
        raw = self.provider.request_json(
            DIALOG_INSTRUCTION, context.model_dump_json(), DialogDecision.model_json_schema()
        )
        try:
            return DialogDecision.model_validate(raw)
        except ValidationError as error:
            raise ProviderError(INVALID_MODEL_RESPONSE) from error
