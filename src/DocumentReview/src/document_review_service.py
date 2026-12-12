import logging
from pathlib import Path
from time import perf_counter, sleep
from uuid import UUID

from llm.base import LLMGateway
from llm.gigachat import GigaChatError, GigaChatProvider
from llm.volgatech import VolgatechError, VolgatechProvider, VolgatechTimeout

from .anonymization.anonymizer import Anonymizer
from .docx_input.loading import load_document
from .docx_input.text_extraction import extract_text
from .instructions.legal_and_accounting_review import DOCUMENT_REVIEW_INSTRUCTION, REVIEW_REQUEST
from .schemas import AnonymizationError, ReviewError, ReviewStatus

ANONYMIZATION_MODEL = "qwen3.5:27b"
ANONYMIZATION_TIMEOUT_SECONDS = 360
STORAGE_ROOT = Path("/storage")
MAX_REVIEW_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
logger = logging.getLogger(__name__)


class DocumentReviewService:
    def __init__(self, gateway: LLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider(
            model=ANONYMIZATION_MODEL, timeout=ANONYMIZATION_TIMEOUT_SECONDS, structured_output=True
        )
        self.anonymizer = Anonymizer(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(DOCUMENT_REVIEW_INSTRUCTION)

    def review_stored_document(
        self, chat_id: UUID, file_id: UUID, *, allow_external: bool,
    ) -> tuple[ReviewStatus, str]:
        """Проверяет сохранённый DOCX и возвращает отчёт или безопасное описание ошибки."""
        source = STORAGE_ROOT / str(chat_id) / f"{file_id}.docx"
        for attempt in range(1, MAX_REVIEW_ATTEMPTS + 1):
            try:
                report = self.review(source, allow_external=allow_external)
                if not report.strip():
                    raise ReviewError("Проверка прервана.")
                return "completed", report
            except VolgatechTimeout:
                if attempt < MAX_REVIEW_ATTEMPTS:
                    logger.warning("Повтор проверки документа %s после истечения времени ожидания", file_id)
                    sleep(RETRY_DELAY_SECONDS)
            except (AnonymizationError, ReviewError, VolgatechError) as error:
                return "failed", str(error)
            except FileNotFoundError:
                return "failed", "Документ не найден."
            except OSError:
                return "failed", "Не удалось прочитать файл для проверки."
            except ValueError:
                return "failed", "Не удалось обработать содержимое DOCX для проверки."
            except Exception as error:
                logger.error("Ошибка проверки документа %s (%s)", file_id, type(error).__name__)
                break

        return "failed", "Проверка не завершена. Документ доступен для скачивания."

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
