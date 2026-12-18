from dataclasses import dataclass

from database.models import Chunk
from database.search import SearchStore
from llm.embeddings import Embedder
from utils.model_loader import load_cross_encoder


@dataclass(frozen=True)
class Passage:
    text: str
    document_id: str
    chunk_id: int
    pages: list[int]
    title: str
    version: str | None


class Retriever:
    """Ищет чанки, релевантные вопросу"""

    CANDIDATES_MULTIPLIER: int = 4
    LINKED_SEARCH_LIMIT: int = 20

    def __init__(
        self,
        store: SearchStore,
        reranker_model_name: str,
    ) -> None:
        self.store = store
        self.embedder = Embedder()
        self.reranker = load_cross_encoder(reranker_model_name)

    def search(self, question: str, top_k: int = 5) -> list[Chunk]:
        """Найти top_k чанков: быстрый поиск + rerank."""
        query_vector = self.embedder.embed_text(question)
        return self._search_by_vector(question, query_vector, top_k)

    def _search_by_vector(self, question: str, vector: list[float], limit: int) -> list[Chunk]:
        candidates = self.store.nearest(vector, limit * self.CANDIDATES_MULTIPLIER)
        if not candidates:
            return []
        return self._rerank(candidates, question)[:limit]

    def contexts(self, question: str, top_k: int = 5) -> list[str]:
        """Дополняет смысловой поиск короткими цитатами из свежих документов."""
        return [passage.text for passage in self.passages(question, top_k)]

    def passages(self, question: str, top_k: int = 5) -> list[Passage]:
        """Сохраняет связь каждой выдержки с исходным фрагментом."""
        query_vector = self.embedder.embed_text(question)
        chunks = self._search_by_vector(question, query_vector, top_k)
        if not chunks:
            return []
        selected = chunks + self._linked_chunks(question, chunks, top_k, query_vector)
        return self._passages(selected, question=question, excerpt_limit=top_k + 1)

    def expand(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Добавляет найденные поправки к исходным результатам."""
        if not chunks:
            return []
        return chunks + self._linked_chunks(question, chunks, limit)

    def format_contexts(
        self, chunks: list[Chunk], *, question: str = "", excerpt_limit: int = 0
    ) -> list[str]:
        """Подписывает чанки и при необходимости добавляет короткие цитаты."""
        return [passage.text for passage in self._passages(chunks, question, excerpt_limit)]

    def _passages(self, chunks: list[Chunk], question: str, excerpt_limit: int) -> list[Passage]:
        """Подписывает результаты поиска и дополнительные цитаты одинаково."""
        if not chunks:
            return []
        if excerpt_limit:
            chunks = chunks + self.store.recent_excerpts(question, {c.id for c in chunks}, excerpt_limit)
        sources = self.store.sources(list({chunk.document_id for chunk in chunks}))
        passages = []
        for chunk in chunks:
            source = sources.get(chunk.document_id)
            text = f"{source.label}\n{chunk.text}" if source else self._dated(chunk.text, chunk.document_date)
            passages.append(Passage(text, chunk.document_id, chunk.id, chunk.page_numbers or [],
                                    source.title if source else "", source.version if source else None))
        return passages

    def _linked_chunks(
        self, question: str, chunks: list[Chunk], limit: int, query_vector: list[float] | None = None,
    ) -> list[Chunk]:
        """Ищет поправки по вопросу и по фрагментам изменяемых документов."""
        by_document: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            by_document.setdefault(chunk.document_id, []).append(chunk)
        links = self.store.amendments(list(by_document))
        if not links:
            return []
        if query_vector is None:
            query_vector = self.embedder.embed_text(question)

        seen_ids = {chunk.id for chunk in chunks}
        ranked: dict[int, tuple[float, Chunk]] = {}
        for document_id, amendment_ids in links.items():
            question_matches = self.store.nearest(query_vector, self.LINKED_SEARCH_LIMIT, amendment_ids)
            for base in by_document.get(document_id, []):
                base_matches = self.store.nearest(base.embedding, self.LINKED_SEARCH_LIMIT, amendment_ids)
                matches = question_matches + base_matches
                candidates = {match.id: match for match in matches if match.id not in seen_ids}
                self._rank_amendments(f"{question}\n{base.text}", list(candidates.values()), ranked)

        best_matches = sorted(ranked.values(), key=lambda match: match[0], reverse=True)
        return [chunk for _, chunk in best_matches[:limit]]

    def _rank_amendments(
        self, query: str, candidates: list[Chunk], ranked: dict[int, tuple[float, Chunk]],
    ) -> None:
        if not candidates:
            return
        scores = self.reranker.predict([(query, chunk.text) for chunk in candidates])
        for candidate, score in zip(candidates, scores):
            previous = ranked.get(candidate.id)
            if previous is None or score > previous[0]:
                ranked[candidate.id] = (score, candidate)

    @staticmethod
    def _dated(passage: str, date: str | None) -> str:
        """Указывает дату источника для проверки актуальности."""
        return f"Документ от {date}\n{passage}" if date else passage

    def _rerank(self, candidates: list[Chunk], question: str) -> list[Chunk]:
        pairs = [(question, chunk.text) for chunk in candidates]
        scores = self.reranker.predict(pairs)

        ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
        return [chunk for chunk, _ in ranked]
