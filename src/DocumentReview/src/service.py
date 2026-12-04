import logging
from pathlib import Path
from time import perf_counter

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechProvider

from .anonymization_checker import AnonymizationChecker
from .anonymizer import Anonymizer
from .document_utils import extract_text, load_document
from .prompts import REVIEW_PROMPT, REVIEW_REQUEST
from .schemas import CheckResult, ReviewError

logger = logging.getLogger("uvicorn.error")


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider.for_documents(think=False, structured_output=True)
        self.anonymizer = Anonymizer(self.model)
        self.checker = AnonymizationChecker(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(REVIEW_PROMPT)


    def review(self, source: str | Path, *, allow_external: bool = False) -> str:
        """Отправляет проверенный текст для внешнего анализа."""
        if allow_external is not True:
            raise ReviewError("Для этого документа требуется явное разрешение внешней отправки.")

        anonymized_text, result = self._prepare_review(source)

        if not result.safe:
            raise ReviewError(f"{result.message} Отправка в GigaChat заблокирована.")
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
        started = perf_counter()
        try:
            anonymized_paragraphs = self.anonymizer.anonymize(document.paragraphs, components=document.components)
        finally:
            logger.info("Обезличивание: %.1f с", perf_counter() - started)
        started = perf_counter()
        try:
            result = self.checker.check(document.paragraphs, anonymized_paragraphs)
        finally:
            logger.info("Повторная проверка: %.1f с", perf_counter() - started)

        return document.format(anonymized_paragraphs), result
