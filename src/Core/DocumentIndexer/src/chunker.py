import logging
from typing import TypedDict

from docling_core.transforms.chunker.doc_chunk import DocChunk
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.types.doc.document import DoclingDocument
from transformers import AutoTokenizer

from settings import ModelOptions


logger = logging.getLogger(__name__)


class DocumentChunk(TypedDict):
    text: str
    chunk_index: int
    headings: list[str]
    page_numbers: list[int]


class DocumentChunker:
    """Разбивает DoclingDocument на чанки."""

    def __init__(
        self,
        model_name: str,
        max_tokens: int = 256,
    ) -> None:
        tokenizer = load_tokenizer(model_name)
        self.chunker = HybridChunker(
            tokenizer=HuggingFaceTokenizer(tokenizer=tokenizer, max_tokens=max_tokens), merge_peers=True)

    def chunk(self, document: DoclingDocument) -> list[DocumentChunk]:
        """Возвращает текст, заголовки и страницы каждого фрагмента."""
        chunks: list[DocumentChunk] = []
        for chunk_index, chunk in enumerate(self.chunker.chunk(dl_doc=document)):
            if not isinstance(chunk, DocChunk):
                raise TypeError(f"Unexpected chunk type: {type(chunk).__name__}")

            chunks.append(
                {
                    "text": self.chunker.contextualize(chunk=chunk),
                    "chunk_index": chunk_index,
                    "headings": chunk.meta.headings or [],
                    "page_numbers": self._extract_page_numbers(chunk),
                }
            )

        logger.info("Document chunked into %d chunks", len(chunks))
        return chunks

    @staticmethod
    def _extract_page_numbers(chunk: DocChunk) -> list[int]:
        """Собирает и сортирует уникальные номера страниц, к которым относится чанк."""
        page_numbers = {
            provenance.page_no
            for item in chunk.meta.doc_items
            for provenance in item.prov or []
        }
        return sorted(page_numbers)


def load_tokenizer(model_name: str):
    """Использует локальный токенизатор или сохраняет его при первом запуске."""
    path = ModelOptions.from_environment().models_dir / model_name.replace("/", "--")
    try:
        return AutoTokenizer.from_pretrained(str(path), local_files_only=True)
    except OSError:
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        path.mkdir(parents=True, exist_ok=True)
        tokenizer.save_pretrained(str(path))
        return tokenizer
