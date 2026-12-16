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
        candidates = self._vector_search(question, top_k * self.CANDIDATES_MULTIPLIER)
        if not candidates:
            return []
        return self._rerank(candidates, question)[:top_k]

    def contexts(self, question: str, top_k: int = 5) -> list[str]:
        """Дополняет смысловой поиск короткими цитатами из свежих документов."""
        return [passage.text for passage in self.passages(question, top_k)]

    def passages(self, question: str, top_k: int = 5) -> list[Passage]:
        """Сохраняет связь каждой выдержки с исходным фрагментом."""
        chunks = self.search(question, top_k)
        if not chunks:
            return []
        selected = self.expand(question, chunks, top_k)
        return self._passages(selected, question=question, excerpt_limit=top_k + 1)

    def expand(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Добавляет найденные поправки к исходным результатам."""
        return chunks + self._linked_chunks(question, chunks, limit) if chunks else []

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

    def _linked_chunks(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Ищет поправки по вопросу и по фрагментам изменяемых документов."""
        links = self.store.amendments(list({c.document_id for c in chunks}))
        if not links:
            return []
        seen_ids = {chunk.id for chunk in chunks}
        ranked = {}
        question_vector = self.embedder.embed_text(question)
        for document_id, amendment_ids in links.items():
            question_matches = self.store.nearest(question_vector, self.LINKED_SEARCH_LIMIT, amendment_ids)
            for base_chunk in chunks:
                if base_chunk.document_id != document_id:
                    continue
                base_matches = self.store.nearest(base_chunk.embedding, self.LINKED_SEARCH_LIMIT, amendment_ids)
                candidates = {
                    chunk.id: chunk for chunk in question_matches + base_matches if chunk.id not in seen_ids
                }
                if not candidates:
                    continue
                query = f"{question}\n{base_chunk.text}"
                scores = self.reranker.predict([(query, chunk.text) for chunk in candidates.values()])
                for candidate, score in zip(candidates.values(), scores):
                    previous = ranked.get(candidate.id)
                    if previous is None or score > previous[0]:
                        ranked[candidate.id] = (score, candidate)
        sorted_matches = sorted(ranked.values(), key=lambda match: match[0], reverse=True)
        return [chunk for _, chunk in sorted_matches[:limit]]

    @staticmethod
    def _dated(passage: str, date: str | None) -> str:
        """Указывает дату источника для проверки актуальности."""
        return f"Документ от {date}\n{passage}" if date else passage

    def _vector_search(self, question: str, limit: int) -> list[Chunk]:
        return self.store.nearest(self.embedder.embed_text(question), limit)

    def _rerank(self, candidates: list[Chunk], question: str) -> list[Chunk]:
        pairs = [(question, chunk.text) for chunk in candidates]
        scores = self.reranker.predict(pairs)

        ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
        return [chunk for chunk, _ in ranked]
