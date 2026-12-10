from template_management.template_models import DocumentTemplate
from .form_decision_agent import FormDecisionAgent
from .models import DialogDecision, DialogSession, DialogState
from .state_handlers import (
    CollectingDataHandler,
    GenerationConfirmationHandler,
    StateHandler,
    TemplateConfirmationHandler,
)


class FormStateDispatcher:
    def __init__(self, agent: FormDecisionAgent):
        self._agent = agent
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
        decision = self._agent.decide(template, session, message)
        return state_handler.handle_state(session, template, decision, message)
