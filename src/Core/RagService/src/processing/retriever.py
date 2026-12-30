from dataclasses import dataclass
from itertools import zip_longest

from configs.config import RerankerOptions
from database.models import Chunk
from database.search import KnowledgeSearchRepository, Source
from llm.embeddings import Embedder
from processing.chunk_reranker import ChunkReranker


@dataclass(frozen=True)
class DocumentFragment:
    """Фрагмент текста со сведениями об источнике для ответа и цитирования."""

    text: str
    document_id: str
    chunk_id: int
    pages: list[int]
    title: str
    version: str | None

    @classmethod
    def from_chunk(cls, chunk: Chunk, source: Source) -> "DocumentFragment":
        return cls(
            text=f"{source.label}\n{chunk.text}",
            document_id=chunk.document_id,
            chunk_id=chunk.id,
            pages=chunk.page_numbers or [],
            title=source.title,
            version=source.version,
        )


class DocumentFragmentRetriever:
    """Подбирает фрагменты документов и связанные поправки для ответа."""

    def __init__(
        self, search_repository: KnowledgeSearchRepository, *, options: RerankerOptions | None = None,
    ) -> None:
        self.search_repository = search_repository
        self.embedder = Embedder()
        options = options or RerankerOptions.from_environment()
        self.candidate_multiplier = options.candidate_multiplier
        self.reranker = ChunkReranker(options)

    def search(self, question: str, top_k: int = 5) -> list[Chunk]:
        """Уточняет порядок результатов векторного поиска для заданного вопроса."""
        query_vector = self.embedder.embed_text(question)
        return self._search_by_vector(question, query_vector, top_k)

    def _search_by_vector(self, question: str, vector: list[float], limit: int) -> list[Chunk]:
        candidate_limit = limit * self.candidate_multiplier
        candidates = self.search_repository.find_nearest_chunks(vector, candidate_limit)
        return self.reranker.rank(question, candidates, limit)

    def retrieve_contexts(self, question: str, top_k: int = 5) -> list[str]:
        """Дополняет смысловой поиск короткими цитатами из свежих документов."""
        fragments = self.retrieve_document_fragments(question, top_k)
        return [fragment.text for fragment in fragments]

    def retrieve_document_fragments(self, question: str, top_k: int = 5) -> list[DocumentFragment]:
        """Сохраняет связь каждой выдержки с исходным фрагментом."""
        query_vector = self.embedder.embed_text(question)
        chunks = self._search_by_vector(question, query_vector, top_k)
        if not chunks:
            return []
        amendments = self._find_amendment_chunks(question, chunks, top_k, query_vector)
        selected = chunks + amendments
        return self._build_document_fragments(selected, question=question, excerpt_limit=top_k + 1)

    def expand(self, question: str, chunks: list[Chunk], limit: int) -> list[Chunk]:
        """Добавляет найденные поправки к исходным результатам."""
        if not chunks:
            return []
        return chunks + self._find_amendment_chunks(question, chunks, limit)

    def format_contexts(self, chunks: list[Chunk], *, question: str = "", excerpt_limit: int = 0) -> list[str]:
        """Подписывает чанки и при необходимости добавляет короткие цитаты."""
        document_fragments = self._build_document_fragments(chunks, question, excerpt_limit)
        return [document_fragment.text for document_fragment in document_fragments]

    def _build_document_fragments(
        self,
        chunks: list[Chunk],
        question: str,
        excerpt_limit: int,
    ) -> list[DocumentFragment]:
        """Подписывает результаты поиска и дополнительные цитаты одинаково."""
        if not chunks:
            return []
        if excerpt_limit:
            chunks = chunks + self.search_repository.find_recent_excerpts(
                question, {chunk.id for chunk in chunks}, excerpt_limit
            )
        sources = self.search_repository.get_document_sources(list({chunk.document_id for chunk in chunks}))
        document_fragments = []
        for chunk in chunks:
            source = sources.get(chunk.document_id)
            if source is None:
                # После ранжирования документ уже могли снять с публикации.
                continue
            document_fragments.append(DocumentFragment.from_chunk(chunk, source))
        return document_fragments

    def _find_amendment_chunks(
        self,
        question: str,
        chunks: list[Chunk],
        limit: int,
        query_vector: list[float] | None = None,
    ) -> list[Chunk]:
        """Ищет поправки по вопросу и по фрагментам изменяемых документов."""
        by_document: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            by_document.setdefault(chunk.document_id, []).append(chunk)
        links = self.search_repository.find_amendment_ids(list(by_document))
        if not links:
            return []
        if query_vector is None:
            query_vector = self.embedder.embed_text(question)

        rankings = []
        # В начале каждой выдачи могут повторяться фрагменты из основной пятёрки.
        candidate_limit = limit + len(chunks)
        for document_id, amendment_ids in links.items():
            vectors = [query_vector]
            vectors.extend(base.embedding for base in by_document[document_id])
            for vector in vectors:
                matches = self.search_repository.find_nearest_chunks(vector, candidate_limit, amendment_ids)
                rankings.append(matches)

        return self._merge_amendment_matches(rankings, {chunk.id for chunk in chunks}, limit)

    @staticmethod
    def _merge_amendment_matches(
        rankings: list[list[Chunk]],
        seen_ids: set[int],
        limit: int,
    ) -> list[Chunk]:
        """Берёт по одному результату с каждой позиции, начиная с поиска по вопросу."""
        selected = []
        for same_rank in zip_longest(*rankings):
            for chunk in same_rank:
                if chunk is None or chunk.id in seen_ids:
                    continue
                seen_ids.add(chunk.id)
                selected.append(chunk)
                if len(selected) == limit:
                    return selected
        return selected
