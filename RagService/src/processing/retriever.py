from database.models import Chunk
from database.search import SearchStore
from processing.embedder import Embedder
from utils.model_loader import ModelLoader


class Retriever:
    """Ищет чанки, релевантные вопросу"""

    CANDIDATES_MULTIPLIER: int = 4

    def __init__(
        self,
        store: SearchStore,
        embedder_model_name: str,
        reranker_model_name: str,
    ) -> None:
        self.store = store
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
        selected = self.expand(question, chunks, top_k)
        return self.format_contexts(selected, question=question, excerpt_limit=top_k + 1)

    def expand(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Добавляет найденные поправки к исходным результатам."""
        return chunks + self._linked_chunks(question, chunks, limit) if chunks else []

    def format_contexts(
        self, chunks: list[Chunk], *, question: str = "", excerpt_limit: int = 0
    ) -> list[str]:
        """Подписывает чанки и при необходимости добавляет короткие цитаты."""
        if not chunks:
            return []
        records = [(c.document_id, c.text, c.document_date) for c in chunks]
        if excerpt_limit:
            records.extend(self.store.recent_excerpts(question, {c.id for c in chunks}, excerpt_limit))
        sources = self.store.sources(list({doc for doc, _, _ in records}))
        return [f"{sources[doc]}\n{value}" if doc in sources else self._dated(value, date)
                for doc, value, date in records]

    def _linked_chunks(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Ищет поправки по вопросу и по фрагментам изменяемых документов."""
        links = self.store.amendments(list({c.document_id for c in chunks}))
        if not links:
            return []
        seen = {c.id for c in chunks}
        ranked = {}
        vector = self.embedder.embed_text(question)
        for doc, amendments in links.items():
            common = self.store.nearest(vector, 20, amendments)
            for base in (c for c in chunks if c.document_id == doc):
                matches = common + self.store.nearest(base.embedding, 20, amendments)
                candidates = {c.id: c for c in matches if c.id not in seen}
                if candidates:
                    query = f"{question}\n{base.text}"
                    scores = self.reranker.predict([(query, c.text) for c in candidates.values()])
                    for c, score in zip(candidates.values(), scores):
                        if c.id not in ranked or score > ranked[c.id][0]:
                            ranked[c.id] = (score, c)
        return [item[1] for item in sorted(ranked.values(), key=lambda item: item[0], reverse=True)[:limit]]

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
