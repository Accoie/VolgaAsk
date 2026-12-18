"""Поиск и подготовка ответа по контексту диалога."""
import asyncio
import json
from typing import Annotated

from llm.conversation import HistoryEntry, QuestionKind
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .citations import extract_citations, reference
from .generator import Generator
from .retriever import Passage, Retriever


class Source(BaseModel):
    title: str
    pages: list[int]


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    search_query: str = Field(default="", max_length=4000)
    kind: QuestionKind = QuestionKind.NEW
    history: list[HistoryEntry] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


    @model_validator(mode="after")
    def default_search_query(self):
        """Прямые клиенты /chat могут передать только вопрос."""
        if not self.search_query:
            self.search_query = self.question
        return self


class AnswerService:
    """Выбирает источник ответа и возвращает токены с использованными ссылками."""

    def __init__(self, search: Retriever, generation: Generator):
        self.search = search
        self.generation = generation
        self.model_lock = asyncio.Lock()

    async def answer(self, request: Question):
        """Отвечает без повторного поиска, когда достаточно предыдущей реплики."""
        if request.kind == QuestionKind.SOURCE and request.history and request.sources:
            references = [format_source(source) for source in request.sources]
            yield {"type": "token", "text": "\n\n".join(references)}
            yield {"type": "done", "sources": []}
            return

        instruction = conversation_instruction(request)
        passages = []
        if not instruction:
            passages = await self.find_passages(request)
            if not passages:
                instruction = "Сообщи, что поиск не дал материалов для ответа. Попроси уточнить запрос, не придумывай факты."

        cited: dict[int, Passage] = {}
        contexts = [passage.text for passage in passages]
        history = json.dumps(request.model_dump(mode="json")["history"], ensure_ascii=False) if request.history else ""
        async for word in self.generation.generate_stream(request.question, contexts, history, instruction=instruction):
            token = extract_citations(word, passages, cited)
            if token:
                yield {"type": "token", "text": token}
        yield {"type": "done", "sources": [reference(passage) for passage in cited.values()]}

    async def find_passages(self, request: Question) -> list[Passage]:
        """Ограничивает одновременную работу модели поиска."""
        async with self.model_lock:
            return await asyncio.to_thread(self.search.passages, request.search_query)


def conversation_instruction(request: Question) -> str:
    """Выбирает задачу модели для реплик без поиска."""
    match request.kind:
        case QuestionKind.SOURCE:
            return "Объясни, что в истории нет сохранённой ссылки для этого ответа. Не называй документы и страницы."
        case QuestionKind.SMALL_TALK:
            return "Кратко и естественно отреагируй на приветствие, благодарность или прощание."
        case QuestionKind.OUT_OF_SCOPE:
            return "Вежливо обозначь тематику помощника Волгатеха и предложи вернуться к ней. Не отвечай на посторонний вопрос."
        case QuestionKind.EXPLANATION | QuestionKind.VERIFICATION | QuestionKind.FOLLOW_UP if not request.history:
            return "Уточни у пользователя тему вопроса, поскольку предыдущего ответа нет."
        case QuestionKind.EXPLANATION:
            return "Объясни проще предыдущий ответ без новых фактов и условий."
    return ""


def format_source(source: Source) -> str:
    """Показывает название и страницы сохранённого источника."""
    title = "`" + source.title.replace("`", "") + "`"
    pages = ", ".join(map(str, source.pages))
    return f"{title}, стр. {pages}" if pages else title
