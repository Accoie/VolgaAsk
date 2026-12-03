from io import BytesIO
from pathlib import Path

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechProvider

from .anonymization_checker import AnonymizationChecker
from .anonymizer import Anonymizer
from .document_utils import load_document, paragraphs
from .prompts import REVIEW_PROMPT, REVIEW_REQUEST
from .schemas import CheckResult, ReviewError


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider.for_documents()
        self.anonymizer = Anonymizer(self.model)
        self.checker = AnonymizationChecker(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(REVIEW_PROMPT)

    def review( self, source: str | Path, *, allow_external: bool = False) -> str:
        """Передаёт проверенную копию после явного разрешения."""
        if allow_external is not True:
            raise ReviewError("Для этого документа требуется явное разрешение внешней отправки.")
        
        copy, result = self._anonymize(source)

        if not result.safe:
            raise ReviewError(f"{result.message} Отправка в GigaChat заблокирована.")
        try:
            text = "\n".join(paragraphs(copy))
            return self.gateway.generate(REVIEW_REQUEST.format(text=text))
        except GigaChatError as error:
            raise ReviewError(str(error)) from error
        
    def _anonymize(self, source: str | Path) -> tuple[bytes, CheckResult]:
        """Обезличивает и проверяет одну копию в памяти."""
        with load_document(source) as stream:
            original = stream.getvalue()
            copy = self.anonymizer.anonymize(BytesIO(original))
        return copy, self.checker.check(paragraphs(original), paragraphs(copy))

    def check(self, source: str | Path) -> CheckResult:
        """Проверяет обезличивание на модели Волгатеха."""
        _, result = self._anonymize(source)
        return result
