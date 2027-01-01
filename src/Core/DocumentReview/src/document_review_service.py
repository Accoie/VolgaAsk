import asyncio
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID

from llm.base import AsyncLLMGateway
from llm.exceptions import GigaChatError, VolgatechError, VolgatechTimeoutError
from llm.gigachat import GigaChatProvider
from llm.volgatech import VolgatechProvider
from volgaask_logging import get_logger

from .anonymization.anonymizer import MAX_DOCUMENT_CHARS, DocumentAnonymizer
from .docx_input.loading import load_document
from .docx_input.text_extraction import ReviewText, extract_review_text
from .instructions.wording import (
    FIELD_SELECTION_INSTRUCTION,
    FIELD_SELECTION_SCHEMA,
    RECOMMENDATION_INSTRUCTION,
    WORDING_INSTRUCTION,
    WORDING_SCHEMA,
)
from .schemas import AnonymizationError, FieldIssue, ReviewError, ReviewStatus

STORAGE_ROOT = Path("/storage")
MAX_REVIEW_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
logger = get_logger(__name__)


class DocumentReviewService:
    def __init__(self, gateway: AsyncLLMGateway | None = None):
        """Подключает модели обезличивания и ревью."""
        self.model = VolgatechProvider.for_anonymization()
        self.anonymizer = DocumentAnonymizer(self.model)
        self.gateway = gateway if gateway is not None else GigaChatProvider(RECOMMENDATION_INSTRUCTION)

    async def review_stored_document(
        self, chat_id: UUID, file_id: UUID, *, allow_external: bool,
    ) -> tuple[ReviewStatus, str]:
        """Проверяет сохранённый DOCX и возвращает отчёт или безопасное описание ошибки."""
        source = STORAGE_ROOT / str(chat_id) / f"{file_id}.docx"
        for attempt in range(1, MAX_REVIEW_ATTEMPTS + 1):
            try:
                report = await self.review(source, allow_external=allow_external)
                if not report.strip():
                    raise ReviewError("Проверка прервана.")
                return "completed", report
            except VolgatechTimeoutError:
                if attempt < MAX_REVIEW_ATTEMPTS:
                    logger.warning("Повтор проверки документа %s после истечения времени ожидания", file_id)
                    await asyncio.sleep(RETRY_DELAY_SECONDS)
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

    async def review(self, source: str | Path, *, allow_external: bool = False) -> str:
        """Проверяет только заполненные поля и запрашивает рекомендации по найденным проблемам."""
        if allow_external is not True:
            raise ReviewError("Для этого документа требуется явное разрешение внешней отправки.")

        document = await asyncio.to_thread(_read_document_text, source)
        explanations = await self._select_explanations(document.fields)
        if not explanations:
            return "В документе нет полей с пояснениями заявителя для проверки."

        findings = await self._review_wording(document, explanations)
        if not findings:
            return "В проверенных полях замечаний нет."
        return await self._recommend_changes(findings)

    async def _select_explanations(self, fields: list[tuple[str, str]]) -> list[int]:
        """Определяет назначение компонентов, передавая только их названия."""
        if not fields:
            return []
        labels = list(dict.fromkeys(label for label, _ in fields))
        if sum(map(len, labels)) > MAX_DOCUMENT_CHARS:
            raise ReviewError("Названия полей превышают лимит проверки.")
        response = await self.model.request_json_async(FIELD_SELECTION_INSTRUCTION, labels, FIELD_SELECTION_SCHEMA)
        selected = response.get("labels")
        if not isinstance(selected, list) or any(label not in labels for label in selected):
            raise ReviewError("Не удалось определить поля для проверки формулировок.")
        return [i for i, (label, _) in enumerate(fields) if label in selected]

    async def _review_wording(self, document: ReviewText, selected: list[int]) -> list[FieldIssue]:
        """Проверяет согласование ответов с неизменяемым текстом бланка."""
        template = "\n".join(document.paragraphs)
        answers = [document.wording_input(index) for index in selected]
        if len(template) + sum(len(answer["line"]) for answer in answers) > MAX_DOCUMENT_CHARS:
            raise ReviewError("Текст заявления превышает лимит проверки формулировок.")
        request = json.dumps({"template": template, "answers": answers}, ensure_ascii=False)
        response = await self.model.request_json_async(WORDING_INSTRUCTION, request, WORDING_SCHEMA)
        return FieldIssue.parse_findings(response, selected, document)

    async def _recommend_changes(self, findings: list[FieldIssue]) -> str:
        """Оставляет исходные ответы и варианты исправлений внутри сервиса."""
        request = json.dumps([{"field": issue.label, "kind": issue.kind} for issue in findings], ensure_ascii=False)
        corrections = "\n\n".join(issue.format_correction() for issue in findings)
        started = perf_counter()
        try:
            report = await self.gateway.generate_async(request)
            if not report.strip():
                raise GigaChatError("GigaChat вернул пустой отчёт.")
            return f"{corrections}\n\n{report}"
        except GigaChatError as error:
            raise ReviewError(f"{error}\n{corrections}") from error
        finally:
            logger.info("Рекомендации GigaChat: %.1f с", perf_counter() - started)

    async def anonymize_text(self, source: str | Path) -> str:
        """Извлекает текст и применяет проверенные замены."""
        document = await asyncio.to_thread(_read_document_text, source)
        started = perf_counter()
        try:
            anonymized_paragraphs = await self.anonymizer.anonymize_for_review(document)
        finally:
            logger.info("Обезличивание: %.1f с", perf_counter() - started)
        return "\n".join(anonymized_paragraphs)


def _read_document_text(source: str | Path) -> ReviewText:
    """Читает абзацы DOCX из файла или ссылки."""
    with load_document(source) as stream:
        return extract_review_text(stream)
