import re
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from database.knowledge_models import DocumentAmendment, KnowledgeDocument
from database.models import Chunk
from sqlalchemy import String, cast, exists, func, literal, literal_column, select
from sqlalchemy.dialects.postgresql import REGCONFIG, aggregate_order_by
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql import Select

QUESTION_WORD = re.compile(r"[^\W_]+")
RUSSIAN_SEARCH_CONFIG = literal_column("'russian'", type_=REGCONFIG())
EXCERPT_OPTIONS = 'MaxFragments=2, MaxWords=24, MinWords=12, StartSel=" ", StopSel=" "'
READY_DOCUMENT_STATUS = "ready"


@dataclass(frozen=True)
class Source:
    title: str
    version: str
    label: str


class KnowledgeSearchRepository(Protocol):
    def find_nearest_chunks(
        self, query_embedding: list[float], limit: int, documents: list[str] | None = None
    ) -> list[Chunk]: ...

    def find_amendment_ids(self, document_ids: list[str]) -> dict[str, list[str]]: ...

    def get_document_sources(self, document_ids: list[str]) -> dict[str, Source]: ...

    def find_recent_excerpts(self, question: str, found: set[int], limit: int) -> list[Chunk]: ...


class PostgresKnowledgeSearchRepository:
    def __init__(self, engine: Engine):
        self.engine = engine
        with engine.connect():
            pass

    def find_amendment_ids(self, document_ids: list[str]) -> dict[str, list[str]]:
        """Загружает поправки к найденным документам."""
        amended_id = cast(DocumentAmendment.target_document_id, String)
        amendment_ids = func.array_agg(cast(KnowledgeDocument.id, String))
        statement = (
            select(amended_id, amendment_ids)
            .join_from(DocumentAmendment, KnowledgeDocument, KnowledgeDocument.id == DocumentAmendment.document_id)
            .where(KnowledgeDocument.status == READY_DOCUMENT_STATUS, amended_id.in_(document_ids))
            .group_by(DocumentAmendment.target_document_id)
        )
        with Session(self.engine) as session:
            return {document_id: list(amendments) for document_id, amendments in session.execute(statement)}

    def get_document_sources(self, document_ids: list[str]) -> dict[str, Source]:
        """Подписывает источники и указывает даты и изменяемые документы."""
        amended_document = aliased(KnowledgeDocument)
        titles_in_order = aggregate_order_by(literal(", "), amended_document.title)
        amended_title_list = func.string_agg(amended_document.title, titles_in_order)
        statement = (
            select(KnowledgeDocument, amended_title_list)
            .outerjoin(DocumentAmendment, DocumentAmendment.document_id == KnowledgeDocument.id)
            .outerjoin(
                amended_document,
                (amended_document.id == DocumentAmendment.target_document_id)
                & (amended_document.status == READY_DOCUMENT_STATUS),
            )
            .where(
                KnowledgeDocument.status == READY_DOCUMENT_STATUS, cast(KnowledgeDocument.id, String).in_(document_ids)
            )
            .group_by(KnowledgeDocument.id)
        )
        with Session(self.engine) as session:
            return {
                str(document.id): Source(
                    document.title,
                    document.checksum,
                    format_source_label(
                        document.title, document.document_date, document.effective_date, amended_titles
                    ),
                )
                for document, amended_titles in session.execute(statement)
            }

    def find_recent_excerpts(self, question: str, found: set[int], limit: int) -> list[Chunk]:
        """Ищет совпадающие словоформы в датированных источниках."""
        words = QUESTION_WORD.findall(question)
        if not words:
            return []
        statement = build_recent_excerpts_query(words, limit)
        with Session(self.engine) as session:
            return [
                Chunk(
                    id=chunk_id, document_id=document_id, text=excerpt, document_date=document_date, page_numbers=pages
                )
                for chunk_id, document_id, document_date, pages, excerpt in session.execute(statement)
                if chunk_id not in found
            ]

    def find_nearest_chunks(
        self, query_embedding: list[float], limit: int, documents: list[str] | None = None
    ) -> list[Chunk]:
        """Ограничивает поиск указанными документами до выбора кандидатов."""
        statement = select(Chunk).where(is_chunk_visible())
        if documents is not None:
            statement = statement.where(Chunk.document_id.in_(documents))
        distance = Chunk.embedding.cosine_distance(query_embedding)
        statement = statement.order_by(distance).limit(limit)
        with Session(self.engine) as session:
            return list(session.scalars(statement))


def format_source_label(
    title: str, document_date: date | None, effective_date: date | None, amended_titles: str | None
) -> str:
    """Форматирует название, даты и связь источника с другими документами."""
    label = (
        f"{title}. Дата документа: {document_date or 'не указана'}. "
        f"Вступление в силу: {effective_date or 'не указано'}."
    )
    if amended_titles:
        label += f" Изменяет: {amended_titles}."
    return label


def build_recent_excerpts_query(words: list[str], limit: int) -> Select:
    """Ограничивает выборку датированных совпадений перед созданием выдержек."""
    search_terms = func.websearch_to_tsquery(RUSSIAN_SEARCH_CONFIG, " OR ".join(words))
    searchable_text = func.to_tsvector(RUSSIAN_SEARCH_CONFIG, Chunk.text)
    relevance = func.ts_rank(searchable_text, search_terms)
    matching_chunks = (
        select(Chunk.id, Chunk.document_id, Chunk.document_date, Chunk.page_numbers, Chunk.text)
        .where(Chunk.document_date.is_not(None), searchable_text.bool_op("@@")(search_terms), is_chunk_visible())
        .order_by(Chunk.document_date.desc(), relevance.desc(), Chunk.id)
        .limit(limit)
        .subquery()
    )
    excerpt = func.ts_headline(RUSSIAN_SEARCH_CONFIG, matching_chunks.c.text, search_terms, EXCERPT_OPTIONS)
    columns = matching_chunks.c
    return select(columns.id, columns.document_id, columns.document_date, columns.page_numbers, excerpt)


def is_chunk_visible():
    """В поиске участвуют только фрагменты опубликованных документов."""
    return exists().where(
        cast(KnowledgeDocument.id, String) == Chunk.document_id,
        KnowledgeDocument.status == READY_DOCUMENT_STATUS,
    )
