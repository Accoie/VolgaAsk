import logging
import re

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from database.models import Chunk
from processing.embedder import Embedder
from utils.model_loader import ModelLoader


logger = logging.getLogger(__name__)


class Retriever:
    """Ищет чанки, релевантные вопросу"""

    CANDIDATES_MULTIPLIER: int = 4

    def __init__(
        self,
        engine: Engine,
        embedder_model_name: str,
        reranker_model_name: str,
    ) -> None:
        self.engine = engine
        with engine.connect():
            pass
        self.embedder = Embedder(ModelLoader.load_embedding_model(embedder_model_name))
        self.reranker = ModelLoader.load_cross_encoder(reranker_model_name)

    def search(self, question: str, top_k: int = 5) -> list[Chunk]:
        """Найти top_k чанков: быстрый поиск + rerank."""
        candidates = self._vector_search(question, top_k * self.CANDIDATES_MULTIPLIER)
        if not candidates:
            return []
        return self._rerank(candidates, question)[:top_k]

    def contexts(self, question: str, top_k: int = 5) -> list[str]:
        """Дополняет смысловой поиск короткими цитатами из свежих документов."""
        chunks = self.search(question, top_k)
        if not chunks:
            return []
        related = self._linked_chunks(question, chunks, top_k)
        selected = chunks + related
        excerpts = self._recent_excerpts(question, {c.id for c in selected}, top_k + 1)
        records = [(c.document_id, c.text, c.document_date) for c in selected] + excerpts
        sources = self._sources(list({doc for doc, _, _ in records}))
        return [f"{sources[doc]}\n{value}" if doc in sources else self._dated(value, date)
                for doc, value, date in records]

    def _linked_chunks(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Ищет поправки по вопросу и по фрагментам изменяемых документов."""
        statement = text("""
            SELECT r.target_document_id::text, array_agg(d.id::text) AS amendments
            FROM kb_document_relations r JOIN kb_documents d ON d.id=r.document_id
            WHERE d.status='ready' AND r.target_document_id::text=ANY(:ids)
            GROUP BY r.target_document_id
        """)
        with Session(self.engine) as session:
            links = dict(session.execute(statement, {"ids": [c.document_id for c in chunks]}).all())
        if not links:
            return []
        seen = {c.id for c in chunks}
        ranked = {}
        vector = self.embedder.embed_text(question)
        for doc, amendments in links.items():
            common = self._nearest(vector, 20, amendments)
            for base in (c for c in chunks if c.document_id == doc):
                matches = common + self._nearest(base.embedding, 20, amendments)
                candidates = {c.id: c for c in matches if c.id not in seen}
                if candidates:
                    query = f"{question}\n{base.text}"
                    scores = self.reranker.predict([(query, c.text) for c in candidates.values()])
                    for c, score in zip(candidates.values(), scores):
                        if c.id not in ranked or score > ranked[c.id][0]:
                            ranked[c.id] = (score, c)
        return [item[1] for item in sorted(ranked.values(), key=lambda item: item[0], reverse=True)[:limit]]

    def _sources(self, ids: list[str]) -> dict[str, str]:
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

    def _recent_excerpts(self, question: str, found: set[int], limit: int) -> list[tuple]:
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

    @staticmethod
    def _dated(passage: str, date: str | None) -> str:
        """Указывает дату источника для проверки актуальности."""
        return f"Документ от {date}\n{passage}" if date else passage

    def _vector_search(self, question: str, limit: int) -> list[Chunk]:
        return self._nearest(self.embedder.embed_text(question), limit)

    def _nearest(self, query_embedding, limit: int, documents: list[str] | None = None) -> list[Chunk]:
        """Ограничивает поиск указанными документами до выбора кандидатов."""
        with Session(self.engine) as session:
            stmt = select(Chunk)
            if documents is not None:
                stmt = stmt.where(Chunk.document_id.in_(documents))
            stmt = stmt.order_by(Chunk.embedding.cosine_distance(query_embedding)).limit(limit)
            return list(session.scalars(stmt).all())

    def _rerank(self, candidates: list[Chunk], question: str) -> list[Chunk]:
        pairs = [(question, chunk.text) for chunk in candidates]
        scores = self.reranker.predict(pairs)

        ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
        return [chunk for chunk, _ in ranked]
