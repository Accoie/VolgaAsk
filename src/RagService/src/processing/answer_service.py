"""Поиск и подготовка ответа по контексту диалога."""
import asyncio
import json
from typing import Annotated

from llm.conversation import HistoryEntry, QuestionKind
from pydantic import BaseModel, Field, StringConstraints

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


class AnswerService:
    """Выбирает источник ответа и возвращает токены с использованными ссылками."""

    def __init__(self, search: Retriever, generation: Generator):
        self.search = search
        self.generation = generation
        self.model_lock = asyncio.Lock()

    async def answer(self, request: Question):
        """Отвечает без повторного поиска, когда достаточно предыдущей реплики."""
        if reply := conversation_reply(request):
            yield {"type": "token", "text": reply}
            yield {"type": "done", "sources": []}
            return

        passages = await self.find_passages(request)
        cited: dict[int, Passage] = {}
        if passages or request.kind == QuestionKind.EXPLANATION:
            contexts = [passage.text for passage in passages]
            history = json.dumps(request.model_dump(mode="json")["history"], ensure_ascii=False) if request.history else ""
            async for word in self.generation.generate_stream(request.question, contexts, history):
                token = extract_citations(word, passages, cited)
                if token:
                    yield {"type": "token", "text": token}
        else:
            yield {"type": "token", "text": "В базе пока нет документов для ответа."}
        yield {"type": "done", "sources": [reference(passage) for passage in cited.values()]}

    async def find_passages(self, request: Question) -> list[Passage]:
        """Ограничивает одновременную работу модели поиска."""
        if request.kind == QuestionKind.EXPLANATION:
            return []
        async with self.model_lock:
            return await asyncio.to_thread(self.search.passages, request.search_query or request.question)


def conversation_reply(request: Question) -> str | None:
    """Отвечает на служебные вопросы без выдуманных источников."""
    match request.kind:
        case QuestionKind.SOURCE:
            if not request.history:
                return "В этом чате ещё нет ответа по теме. Какой документ вы ищете?"
            if not request.sources:
                return "Для предыдущего ответа источник не сохранился. Назвать документ достоверно не могу."
            documents = [format_source(source) for source in request.sources]
            if len(documents) == 1:
                return "Источник предыдущего ответа — " + documents[0] + "."
            return "Источники предыдущего ответа:\n\n- " + "\n- ".join(documents)
        case QuestionKind.SMALL_TALK:
            return "Я здесь, если у вас появятся вопросы о Волгатехе."
        case QuestionKind.OUT_OF_SCOPE:
            return "Я могу помочь с вопросами о Волгатехе и оформлением документов."
        case QuestionKind.EXPLANATION | QuestionKind.VERIFICATION | QuestionKind.FOLLOW_UP if not request.history:
            return "Уточните, пожалуйста, о чём вы спрашиваете?"
    return None


def format_source(source: Source) -> str:
    """Показывает название и страницы сохранённого источника."""
    title = "`" + source.title.replace("`", "") + "`"
    pages = ", ".join(map(str, source.pages))
    return f"{title}, стр. {pages}" if pages else title
