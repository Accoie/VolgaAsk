from collections.abc import Callable
from dataclasses import dataclass, replace

from .intent import Intent, IntentAction, intent
from .model import Predictor
from .state import ChatMode, DocumentState, Draft, GeneratorMode, Message, PublishedTemplate


@dataclass(frozen=True)
class Route:
    draft: dict | None
    answer: str | None = None
    rag_query: str | None = None
    document: dict | None = None


class IntentRouter:
    def __init__(self, find_templates: Callable[[str], list[PublishedTemplate]],
                 advance: Callable[[str, dict | None, GeneratorMode, str | None], dict], predict: Predictor):
        self.find_templates = find_templates
        self.advance = advance
        self.predict = predict

    def route(self, request: Message) -> Route:
        """Выбирает сценарий и передаёт запрос подходящему обработчику."""
        draft = request.session
        if request.mode == ChatMode.REVISE:
            return self.fill(request.question, draft, GeneratorMode.REVISE)
        selected = ChatMode(request.choice) if request.choice else request.mode
        if draft.routing_question and selected in {ChatMode.QUESTION, ChatMode.DOCUMENT}:
            return self.resolve_routing_question(request, selected)
        if selected == ChatMode.QUESTION:
            return self.question(draft, request.question)
        if selected == ChatMode.DOCUMENT:
            return self.fill(request.question, draft, GeneratorMode.CONTINUE if draft.document else GeneratorMode.START)
        template_query = draft.routing_question or request.question
        decision = intent(request, self.find_templates(template_query), self.predict)
        query = request.question
        if decision.mode in {IntentAction.QUESTION, IntentAction.DOCUMENT}:
            query = limit_query(draft.routing_question or decision.topic, query)
        return self.execute(decision, query, draft, request.previous)

    def resolve_routing_question(self, request: Message, selected: ChatMode) -> Route:
        """Применяет выбор пользователя к сохранённой теме."""
        draft = request.session
        query = draft.routing_question
        if not request.choice:
            query = limit_query(query, request.question)
        continues_draft = selected == ChatMode.DOCUMENT and bool(draft.document) and not draft.paused
        if continues_draft:
            return self.fill(query, draft, GeneratorMode.CONTINUE)
        return self.execute(Intent(IntentAction(selected.value)), query, draft, request.previous)

    def execute(self, decision: Intent, question: str, draft: Draft, previous: dict | None) -> Route:
        """Применяет решение и сохраняет состояние разговора."""
        template_id = decision.suggested.id if decision.suggested else None
        match decision.mode:
            case IntentAction.QUESTION:
                return self.question(draft, question)
            case IntentAction.CANCEL:
                return self.cancel()
            case IntentAction.PAUSE:
                return self.pause(draft)
            case IntentAction.RESUME:
                return self.resume(draft)
            case IntentAction.CONTINUE:
                return self.fill(question, draft, GeneratorMode.CONTINUE, template_id)
            case IntentAction.DOCUMENT:
                return self.start_document(question, draft, template_id)
            case IntentAction.REVISE if previous:
                return self.fill(question, Draft.load(previous), GeneratorMode.REVISE)
            case _:
                return self.wait_for_choice(draft, question)

    def start_document(self, question: str, draft: Draft, template_id: str | None) -> Route:
        """Открывает нужный шаблон и возвращает черновик при неудачном поиске."""
        if draft.template_id and draft.template_id == template_id:
            return self.resume(draft)
        result = self.fill(question, Draft(), GeneratorMode.START, template_id)
        started = Draft.load(result.draft)
        if draft.template_id and started.state == DocumentState.AWAITING_DOCUMENT:
            return Route(replace(draft, routing_question="").save(), result.answer)
        return result

    def fill(self, question: str, draft: Draft, mode: GeneratorMode, template_id: str | None = None) -> Route:
        """Передаёт оформительскую реплику генератору."""
        step = self.advance(question, draft.document, mode, template_id)
        state = DocumentState(step["state"])
        updated = Draft() if state in {DocumentState.CANCELLED, DocumentState.GENERATED} else Draft.load(step["session"])
        return Route(updated.save(), step["answer"], document={**step, "state": state})

    @staticmethod
    def cancel() -> Route:
        """Очищает черновик и завершает оформление."""
        return Route(None, "Создание документа отменено. Вы можете задать другой вопрос.")

    @staticmethod
    def resume(draft: Draft) -> Route:
        """Возвращает пользователя к вопросу о документе."""
        return Route(replace(draft, routing_question="", paused=False).save(),
                     "Продолжаем оформление.\n" + draft.message)

    @staticmethod
    def pause(draft: Draft) -> Route:
        """Приостанавливает заполнение до возвращения пользователя."""
        answer = "Что вы хотите узнать?"
        if draft.document:
            answer += " Чтобы вернуться к документу, напишите «продолжим оформление»."
        return Route(replace(draft, routing_question="", paused=bool(draft.document)).save(), answer)

    @staticmethod
    def question(draft: Draft, query: str) -> Route:
        """Возвращает справочный запрос и приостанавливает открытый документ."""
        return Route(replace(draft, routing_question="", paused=bool(draft.document)).save(), rag_query=query)

    @staticmethod
    def wait_for_choice(draft: Draft, question: str) -> Route:
        """Показывает выбор и запоминает исходную реплику."""
        if draft.routing_question:
            return Route(draft.save(), "Выберите «Оформить документ» или «Получить справочный ответ». Можно ответить текстом.")
        return Route(replace(draft, routing_question=question).save(),
                     "Вы хотите оформить документ или получить справочный ответ?")


def limit_query(topic: str, question: str) -> str:
    """Добавляет тему уточнения, сохраняя текущую реплику целиком."""
    available = 4000 - len(question) - 1
    if not topic or available <= 0 or topic.casefold() in question.casefold():
        return question
    return topic[:available] + "\n" + question
