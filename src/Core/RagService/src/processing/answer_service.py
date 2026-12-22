"""Поиск и подготовка ответа по контексту диалога."""
import asyncio
import json
from typing import Annotated

from llm.conversation import HistoryEntry, QuestionKind
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .citations import extract_citations, reference
from .generator import AnswerGenerator
from .instructions import NO_PASSAGES, conversation_instruction
from .retriever import Passage, PassageRetriever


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
    def build_default_search_query(self):
        """Прямые клиенты /chat могут передать только вопрос."""
        if not self.search_query:
            self.search_query = self.question
        return self


class AnswerService:
    """Выбирает источник ответа и возвращает токены с использованными ссылками."""

    def __init__(self, passage_retriever: PassageRetriever, answer_generator: AnswerGenerator):
        self.passage_retriever = passage_retriever
        self.answer_generator = answer_generator
        self.model_lock = asyncio.Lock()

    async def answer(self, request: Question):
        """Отвечает без повторного поиска, когда достаточно предыдущей реплики."""
        if request.kind == QuestionKind.SOURCE and request.history and request.sources:
            references = [format_source(source) for source in request.sources]
            yield {"type": "token", "text": "\n\n".join(references)}
            yield {"type": "done", "sources": []}
            return

        instruction = conversation_instruction(request.kind, bool(request.history))
        passages = []
        if not instruction:
            passages = await self.find_passages(request)
            if not passages:
                instruction = NO_PASSAGES

        cited: dict[int, Passage] = {}
        contexts = [passage.text for passage in passages]
        history = json.dumps(request.model_dump(mode="json")["history"], ensure_ascii=False) if request.history else ""
        async for word in self.answer_generator.generate_stream(request.question, contexts, history, instruction=instruction):
            token = extract_citations(word, passages, cited)
            if token:
                yield {"type": "token", "text": token}
        yield {"type": "done", "sources": [reference(passage) for passage in cited.values()]}

    async def find_passages(self, request: Question) -> list[Passage]:
        """Ограничивает одновременную работу модели поиска."""
        async with self.model_lock:
            return await asyncio.to_thread(self.passage_retriever.retrieve_passages, request.search_query)


def format_source(source: Source) -> str:
    """Показывает название и страницы сохранённого источника."""
    title = "`" + source.title.replace("`", "") + "`"
    pages = ", ".join(map(str, source.pages))
    return f"{title}, стр. {pages}" if pages else title
