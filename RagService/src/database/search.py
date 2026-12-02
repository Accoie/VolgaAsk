import re
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from database.models import Chunk


class SearchStore(Protocol):
    def nearest(self, query_embedding: list[float], limit: int, documents: list[str] | None = None) -> list[Chunk]: ...

    def amendments(self, document_ids: list[str]) -> dict[str, list[str]]: ...

    def sources(self, ids: list[str]) -> dict[str, str]: ...

    def recent_excerpts(self, question: str, found: set[int], limit: int) -> list[tuple[str, str, str]]: ...


class PostgresSearch:
    def __init__(self, engine: Engine):
        self.engine = engine
        with engine.connect():
            pass

    def amendments(self, document_ids: list[str]) -> dict[str, list[str]]:
        """Загружает поправки к найденным документам."""
        statement = text("""
            SELECT r.target_document_id::text, array_agg(d.id::text) AS amendments
            FROM kb_document_relations r JOIN kb_documents d ON d.id=r.document_id
            WHERE d.status='ready' AND r.target_document_id::text=ANY(:ids)
            GROUP BY r.target_document_id
        """)
        with Session(self.engine) as session:
            return dict(session.execute(statement, {"ids": document_ids}).all())

    def sources(self, ids: list[str]) -> dict[str, str]:
        """Подписывает источники и указывает даты и изменяемые документы."""
        statement = text("""
            SELECT d.id::text, d.title, d.document_date, d.effective_date,
                   string_agg(t.title, ', ' ORDER BY t.title) AS targets
            FROM kb_documents d LEFT JOIN kb_document_relations r ON r.document_id=d.id
            LEFT JOIN kb_documents t ON t.id=r.target_document_id
            WHERE d.id::text=ANY(:ids) GROUP BY d.id
        """)
        with Session(self.engine) as session:
            rows = session.execute(statement, {"ids": ids})
            return {r.id: f"{r.title}. Дата документа: {r.document_date or 'не указана'}. "
                    f"Вступление в силу: {r.effective_date or 'не указано'}."
                    + (f" Изменяет: {r.targets}." if r.targets else "") for r in rows}

    def recent_excerpts(self, question: str, found: set[int], limit: int) -> list[tuple[str, str, str]]:
        """Ищет совпадающие словоформы в датированных источниках."""
        words = re.findall(r"[^\W_]+", question, re.UNICODE)
        if not words:
            return []
        statement = text("""
            WITH query AS (SELECT websearch_to_tsquery('russian', :words) AS terms),
            matches AS (
                SELECT id, document_id, document_date, text, terms FROM chunks, query
                WHERE to_tsvector('russian', text) @@ terms AND document_date IS NOT NULL
                ORDER BY document_date DESC, ts_rank(to_tsvector('russian', text), terms) DESC, id
                LIMIT :count
            )
            SELECT id, document_id, document_date, ts_headline('russian', text, terms,
                'MaxFragments=2, MaxWords=24, MinWords=12, StartSel=" ", StopSel=" "') AS excerpt FROM matches
        """)
        with Session(self.engine) as session:
            rows = session.execute(statement, {"words": " OR ".join(words), "count": limit})
            return [(row.document_id, row.excerpt, row.document_date) for row in rows if row.id not in found]

    def nearest(self, query_embedding: list[float], limit: int, documents: list[str] | None = None) -> list[Chunk]:
        """Ограничивает поиск указанными документами до выбора кандидатов."""
        with Session(self.engine) as session:
            stmt = select(Chunk)
            if documents is not None:
                stmt = stmt.where(Chunk.document_id.in_(documents))
            stmt = stmt.order_by(Chunk.embedding.cosine_distance(query_embedding)).limit(limit)
            return list(session.scalars(stmt).all())
