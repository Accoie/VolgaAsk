import logging
from pathlib import Path
from time import perf_counter

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechProvider

from .anonymization.anonymizer import Anonymizer
from .docx_input.loading import load_document
from .docx_input.text_extraction import extract_text
from .instructions.legal_and_accounting_review import DOCUMENT_REVIEW_INSTRUCTION, REVIEW_REQUEST
from .schemas import ReviewError

ANONYMIZATION_MODEL = "qwen3.5:27b"
ANONYMIZATION_TIMEOUT_SECONDS = 360
logger = logging.getLogger("uvicorn.error")


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider(
            model=ANONYMIZATION_MODEL, timeout=ANONYMIZATION_TIMEOUT_SECONDS, structured_output=True
        )
        self.anonymizer = Anonymizer(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(DOCUMENT_REVIEW_INSTRUCTION)

    def review(self, source: str | Path, *, allow_external: bool = False) -> str:
        """Отправляет обезличенный текст для внешнего анализа."""
        if allow_external is not True:
            raise ReviewError("Для этого документа требуется явное разрешение внешней отправки.")

        anonymized_text = self._anonymized_text(source)
        started = perf_counter()
        try:
            return self.gateway.generate(REVIEW_REQUEST.format(text=anonymized_text))
        except GigaChatError as error:
            raise ReviewError(str(error)) from error
        finally:
            logger.info("Проверка GigaChat: %.1f с", perf_counter() - started)

    def check(self, source: str | Path) -> str:
        """Выполняет обезличивание и сообщает результат без внешнего анализа."""
        self._anonymized_text(source)
        return "Обезличивание выполнено."

    def _anonymized_text(self, source: str | Path) -> str:
        """Извлекает текст и применяет проверенные замены."""
        with load_document(source) as stream:
            document = extract_text(stream)
        started = perf_counter()
        try:
            anonymized_paragraphs = self.anonymizer.anonymize(document.paragraphs, components=document.components)
        finally:
            logger.info("Обезличивание: %.1f с", perf_counter() - started)
        return document.format(anonymized_paragraphs)
