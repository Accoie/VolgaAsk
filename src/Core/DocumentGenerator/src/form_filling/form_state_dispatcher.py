from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from template_contracts.literal_text import parse_integer
from template_contracts.template_models import DocumentTemplate, FieldType

from .context import build_form_context
from .fields import list_missing_required_fields
from .form_message_interpreter import FormMessageInterpreter
from .form_replies import FormReplyWriter
from .models import DialogAction, DialogDecision, DialogSession, DialogState
from .state_handlers import (
    FieldCollectionHandler,
    FormStateHandler,
    GenerationConfirmationHandler,
)
from .state_handlers.form_transitions import FormTransitions


class FormStateDispatcher:
    def __init__(self, interpreter: FormMessageInterpreter):
        self._interpreter = interpreter
        self._transitions = FormTransitions(FormReplyWriter(interpreter.provider))
        generation_confirmation = GenerationConfirmationHandler(self._transitions)
        self._state_handlers: dict[DialogState, FormStateHandler] = {
            DialogState.COLLECTING_DATA: FieldCollectionHandler(self._transitions),
            DialogState.AWAITING_GENERATION_CONFIRMATION: generation_confirmation,
            DialogState.GENERATED: generation_confirmation,
        }

    def start_form(self, session: DialogSession, template: DocumentTemplate, profile: dict[str, str | int]) -> None:
        """Подставляет только проверенные данные компонентов выбранного документа."""
        session.template_id = template.id
        session.values = FieldValidator.resolve_template_defaults(template)
        session.profile_keys.clear()
        for field in template.fields:
            if not field.profile_key:
                continue
            value = profile.get(field.profile_key)
            if value is None:
                continue
            try:
                session.values[field.key] = FieldValidator.validate_value(field, value)
            except FieldError:
                continue
            session.profile_keys.append(field.key)
        self._transitions.advance_form_state(session, template, None, [])

    def dispatch_state(
        self, session: DialogSession, template: DocumentTemplate, message: str, *, confirm: bool = False
    ) -> DialogDecision | None:
        """Получает решение модели и передаёт его обработчику текущего состояния."""
        state_handler = self._state_handlers[session.state]
        decision = self._resolve_form_action(session, template, message, confirm)
        if decision.action == DialogAction.GENERATE and not confirm and session.state != DialogState.GENERATED:
            self._transitions.advance_form_state(session, template, None, [])
            session.ready_to_render = False
            return None
        return state_handler.handle_state(session, template, decision, message)

    def _resolve_form_action(
        self, session: DialogSession, template: DocumentTemplate, message: str, confirm: bool
    ) -> DialogDecision:
        """Применяет однозначные ответы локально, остальные разбирает модель."""
        if session.state == DialogState.AWAITING_GENERATION_CONFIRMATION and confirm:
            return DialogDecision(
                action=DialogAction.GENERATE,
                updates={},
                replacements=[],
                restore_fields=[],
                reply="",
                reply_state=DialogState.GENERATED,
            )
        if session.state == DialogState.COLLECTING_DATA:
            answer = self._parse_direct_answer(session, template, message)
            if answer is not None:
                return answer
        return self._interpreter.interpret_message(build_form_context(template, session, message))

    @staticmethod
    def _parse_direct_answer(session: DialogSession, template: DocumentTemplate, message: str) -> DialogDecision | None:
        """Принимает выбранный вариант, целое число или явно введённую дату."""
        missing = list_missing_required_fields(session, template)
        if not missing:
            return None
        field = missing[0]
        value: str | int = message
        if field.type == FieldType.INTEGER:
            number = parse_integer(message.strip())
            if number is None:
                return None
            value = number
        elif field.type == FieldType.DATE:
            if not all(char.isdecimal() or char in ".-" for char in message):
                return None
        elif message not in field.options:
            return None
        return DialogDecision(
            action=DialogAction.UPDATE,
            updates={field.key: value},
            evidence={field.key: message},
            replacements=[],
            restore_fields=[],
            reply="",
            reply_state=session.state,
        )
