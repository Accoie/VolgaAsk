"""Поиск и подготовка ответа по контексту диалога."""

import asyncio
from typing import Annotated

from llm.conversation import HistoryEntry, QuestionKind
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .citations import extract_citations, reference
from .generator import AnswerGenerator
from .instructions import NO_DOCUMENT_FRAGMENTS, document_instruction
from .retriever import DocumentFragment, DocumentFragmentRetriever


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
        if self.kind in (QuestionKind.SMALL_TALK, QuestionKind.OUT_OF_SCOPE):
            raise ValueError("Для реплик без обращения к документам используется IntentRouter.")
        if not self.search_query:
            self.search_query = self.question
        return self


class AnswerService:
    """Выбирает источник ответа и возвращает токены с использованными ссылками."""

    def __init__(self, document_fragment_retriever: DocumentFragmentRetriever, answer_generator: AnswerGenerator):
        self.document_fragment_retriever = document_fragment_retriever
        self.answer_generator = answer_generator
        self.model_lock = asyncio.Lock()

    async def answer(self, request: Question):
        """Отвечает без повторного поиска, когда достаточно предыдущей реплики."""
        if request.kind == QuestionKind.SOURCE and request.history and request.sources:
            references = [format_source(source) for source in request.sources]
            yield {"type": "token", "text": "\n\n".join(references)}
            yield {"type": "done", "sources": []}
            return

        instruction = document_instruction(request.kind, request.history)
        document_fragments = []
        if not instruction:
            document_fragments = await self.find_document_fragments(request)
            if not document_fragments:
                instruction = NO_DOCUMENT_FRAGMENTS

        cited: dict[int, DocumentFragment] = {}
        contexts = [document_fragment.text for document_fragment in document_fragments]
        async for word in self.answer_generator.generate_stream(
            request.question, contexts, request.history, instruction=instruction
        ):
            token = extract_citations(word, document_fragments, cited)
            if token:
                yield {"type": "token", "text": token}
        yield {"type": "done", "sources": [reference(document_fragment) for document_fragment in cited.values()]}

    async def find_document_fragments(self, request: Question) -> list[DocumentFragment]:
        """Ограничивает одновременную работу модели поиска."""
        async with self.model_lock:
            return await asyncio.to_thread(
                self.document_fragment_retriever.retrieve_document_fragments,
                request.search_query,
            )


def format_source(source: Source) -> str:
    """Показывает название и страницы сохранённого источника."""
    title = "`" + source.title.replace("`", "") + "`"
    pages = ", ".join(map(str, source.pages))
    return f"{title}, стр. {pages}" if pages else title
