from template_management.template_models import DocumentTemplate
from .context import build_form_context
from .form_message_interpreter import FormMessageInterpreter
from .models import DialogDecision, DialogSession, DialogState
from .state_handlers import (
    CollectingDataHandler,
    GenerationConfirmationHandler,
    StateHandler,
    TemplateConfirmationHandler,
)


class FormStateDispatcher:
    def __init__(self, interpreter: FormMessageInterpreter):
        self._interpreter = interpreter
        generation_confirmation = GenerationConfirmationHandler()
        self._state_handlers: dict[DialogState, StateHandler] = {
            DialogState.AWAITING_TEMPLATE_CONFIRMATION: TemplateConfirmationHandler(),
            DialogState.COLLECTING_DATA: CollectingDataHandler(),
            DialogState.AWAITING_GENERATION_CONFIRMATION: generation_confirmation,
            DialogState.GENERATED: generation_confirmation,
        }

    def dispatch_state(
        self, session: DialogSession, template: DocumentTemplate, message: str
    ) -> DialogDecision | None:
        """Получает решение модели и передаёт его обработчику текущего состояния."""
        state_handler = self._state_handlers[session.state]
        context = build_form_context(template, session, message)
        decision = self._interpreter.interpret_message(context)
        return state_handler.handle_state(session, template, decision, message)
