from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, field_validator

from .docx_input.text_extraction import ReviewText

REPLACEMENT_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraph_index": {"type": "integer"},
        "original": {"type": "string"},
        "replacement": {"type": "string"},
    },
    "required": ["paragraph_index", "original", "replacement"],
    "additionalProperties": False,
}

REPLACEMENTS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": REPLACEMENT_ITEM_SCHEMA}},
    "required": ["items"],
    "additionalProperties": False,
}

ReviewStatus = Literal["completed", "failed"]


class ReviewCommand(BaseModel):
    allow_external: bool = Field(default=False, strict=True)
    message_id: UUID
    message_type: Literal["review_document"]
    turn_id: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
    chat_id: UUID
    file_id: UUID

    @field_validator("message_id", "chat_id", "file_id")
    @classmethod
    def require_nonempty_id(cls, value: UUID) -> UUID:
        if not value.int:
            raise ValueError("Идентификатор команды не может быть пустым.")
        return value


class ReviewResult(BaseModel):
    message_id: UUID
    request_id: UUID
    turn_id: int
    chat_id: UUID
    file_id: UUID
    status: ReviewStatus
    report: str


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""


class FieldIssue(BaseModel):
    label: str
    kind: Literal["style", "grammar", "format"]
    replacement: str

    def format_correction(self) -> str:
        heading = f"**«{self.label}»**"
        if not self.replacement:
            return heading
        return f"{heading}\n\nВариант для вставки: «{self.replacement}»"

    @classmethod
    def parse_findings(cls, response: dict, selected: list[int], document: ReviewText) -> list["FieldIssue"]:
        """Принимает только одно замечание на каждое переданное модели поле."""
        issues = response.get("issues")
        if not isinstance(issues, list):
            raise ReviewError("Не удалось проверить формулировки полей.")
        remaining = set(selected)
        findings = []
        for issue in issues:
            index = issue.get("id") if isinstance(issue, dict) else None
            if type(index) is not int or index not in remaining:
                raise ReviewError("Некорректный номер поля в результате проверки.")
            remaining.remove(index)
            label, original = document.fields[index]
            replacement = cls._extract_replacement(issue.get("corrected_line"), document.boundaries(index))
            if replacement and normalize_wording(replacement) == normalize_wording(original):
                continue
            try:
                finding = cls.model_validate({"label": label, "kind": issue.get("kind"), "replacement": replacement})
            except ValidationError as error:
                raise ReviewError("Не удалось прочитать исправление поля.") from error
            findings.append(finding)
        return findings

    @staticmethod
    def _extract_replacement(line: object, boundaries: tuple[str, str]) -> str:
        """Отбрасывает предложение, если модель изменила печатную часть бланка."""
        before, after = boundaries
        if not isinstance(line, str) or not line.startswith(before) or not line.endswith(after):
            return ""
        return line[len(before):len(line) - len(after)].strip()


def normalize_wording(text: str) -> str:
    """Не считает замену ё на е и пробелы самостоятельным замечанием."""
    return " ".join(text.split()).replace("ё", "е").replace("Ё", "Е")
