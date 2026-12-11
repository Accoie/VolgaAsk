import logging
from pathlib import Path
from time import perf_counter

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechProvider

from .anonymization.anonymization_checker import AnonymizationChecker
from .anonymization.anonymizer import Anonymizer
from .docx_input.loading import load_document
from .docx_input.text_extraction import DocumentText, extract_text
from .instructions.legal_and_accounting_review import DOCUMENT_REVIEW_INSTRUCTION, REVIEW_REQUEST
from .schemas import CheckResult, ReviewError

EXTERNAL_REVIEW_PERMISSION_REQUIRED = "Для этого документа требуется явное разрешение внешней отправки."
EXTERNAL_REVIEW_BLOCKED = "{message} Отправка в GigaChat заблокирована."

logger = logging.getLogger("uvicorn.error")


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider.for_documents(think=False, structured_output=True)
        self.anonymizer = Anonymizer(self.model)
        self.checker = AnonymizationChecker(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(DOCUMENT_REVIEW_INSTRUCTION)

    def review(self, source: str | Path, *, allow_external: bool = False) -> str:
        """Отправляет проверенный текст для внешнего анализа."""
        if allow_external is not True:
            raise ReviewError(EXTERNAL_REVIEW_PERMISSION_REQUIRED)

        anonymized_text, result = self._prepare_review(source)

        if not result.safe:
            raise ReviewError(EXTERNAL_REVIEW_BLOCKED.format(message=result.message))
        started = perf_counter()
        try:
            return self.gateway.generate(REVIEW_REQUEST.format(text=anonymized_text))
        except GigaChatError as error:
            raise ReviewError(str(error)) from error
        finally:
            logger.info("Проверка GigaChat: %.1f с", perf_counter() - started)

    def check(self, source: str | Path) -> CheckResult:
        """Проверяет обезличивание на модели Волгатеха."""
        _, result = self._prepare_review(source)

        return result

    def _prepare_review(self, source: str | Path) -> tuple[str, CheckResult]:
        """Проверяет абзацы обезличенной копии перед анализом."""
        with load_document(source) as stream:
            document = extract_text(stream)
        anonymized_paragraphs = self._anonymize_document(document)
        result = self._check_anonymized_paragraphs(document.paragraphs, anonymized_paragraphs)
        return document.format(anonymized_paragraphs), result

    def _anonymize_document(self, document: DocumentText) -> list[str]:
        """Обезличивает размеченные компоненты и свободный текст документа."""
        started = perf_counter()
        try:
            return self.anonymizer.anonymize(document.paragraphs, components=document.components)
        finally:
            logger.info("Обезличивание: %.1f с", perf_counter() - started)

    def _check_anonymized_paragraphs(self, original: list[str], anonymized: list[str]) -> CheckResult:
        """Сравнивает обработанные абзацы с оригиналом перед отправкой."""
        started = perf_counter()
        try:
            return self.checker.check(original, anonymized)
        finally:
            logger.info("Повторная проверка: %.1f с", perf_counter() - started)
