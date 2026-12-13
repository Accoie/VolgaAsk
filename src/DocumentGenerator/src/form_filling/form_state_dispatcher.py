from template_management.field_validation import FieldValidator
from template_management.template_models import DocumentTemplate
from .action_handlers import UpdateHandler
from .context import build_form_context
from .form_message_interpreter import FormMessageInterpreter
from .models import DialogDecision, DialogSession, DialogState
from .state_handlers.form_transitions import advance_form_state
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

    def start_form(self, session: DialogSession, template: DocumentTemplate, initial_data: str) -> None:
        """Применяет значения по умолчанию и проверенные данные первой реплики."""
        values = FieldValidator.resolve_template_defaults(template)
        errors = []
        if initial_data:
            draft = DialogSession(state=DialogState.COLLECTING_DATA, values=values)
            context = build_form_context(template, draft, initial_data)
            decision = self._interpreter.interpret_message(context)
            updates, errors = UpdateHandler.validate_requested_updates(template, values, decision, [initial_data])
            values.update(updates)

        session.template_id = template.id
        session.values = values
        session.initial_messages.clear()
        advance_form_state(session, template, None, errors)

    def dispatch_state(
        self, session: DialogSession, template: DocumentTemplate, message: str
    ) -> DialogDecision | None:
        """Получает решение модели и передаёт его обработчику текущего состояния."""
        state_handler = self._state_handlers[session.state]
        context = build_form_context(template, session, message)
        decision = self._interpreter.interpret_message(context)
        return state_handler.handle_state(session, template, decision, message)
