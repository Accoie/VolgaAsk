import logging
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from time import perf_counter

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechProvider

from .anonymization_checker import AnonymizationChecker
from .anonymizer import anonymize
from .document_utils import load_document, paragraphs
from .prompts import REVIEW_PROMPT, REVIEW_REQUEST
from .schemas import CheckResult, ReviewError


@contextmanager
def timed_stage(name: str):
    """Записывает длительность этапа без содержимого документа."""
    started = perf_counter()
    try:
        yield
    finally:
        logging.getLogger("uvicorn.error").info("DocumentReview %s %.1f s", name, perf_counter() - started)


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider.for_documents()
        self.checker = AnonymizationChecker(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(REVIEW_PROMPT)

    def _prepare(self, source: str | Path) -> tuple[bytes, CheckResult]:
        """Обезличивает и проверяет одну копию в памяти."""
        with load_document(source) as stream:
            original = stream.getvalue()
            with timed_stage("anonymize"):
                copy = anonymize(BytesIO(original), self.model)
        with timed_stage("check"):
            return copy, self.checker.check(paragraphs(original), paragraphs(copy))

    def check(self, source: str | Path) -> CheckResult:
        """Проверяет обезличивание на модели Волгатеха."""
        _, result = self._prepare(source)
        return result

    def review(
        self, source: str | Path, *, allow_external: bool = False
    ) -> str:
        """Передаёт проверенную копию после явного разрешения."""
        if allow_external is not True:
            raise ReviewError("Для этого документа требуется явное разрешение внешней отправки.")
        copy, result = self._prepare(source)
        if not result.safe:
            raise ReviewError(f"{result.message} Отправка в GigaChat заблокирована.")
        try:
            text = "\n".join(paragraphs(copy))
            with timed_stage("gigachat"):
                return self.gateway.review(REVIEW_REQUEST.format(text=text))
        except GigaChatError as error:
            raise ReviewError(str(error)) from error
