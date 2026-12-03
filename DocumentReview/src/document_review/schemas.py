from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

CheckVerdict = Literal["safe", "leak", "content_changed", "uncertain"]
CHECK_MESSAGES = {
    "safe": "Проверка обезличивания пройдена.",
    "leak": "В обезличенной копии остались исходные персональные данные.",
    "content_changed": "По оценке модели, при обезличивании изменилось содержание документа.",
    "uncertain": "Модель Волгатеха не смогла уверенно подтвердить обезличивание.",
}


class CheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    safe: StrictBool
    verdict: CheckVerdict

    @property
    def message(self) -> str:
        """Возвращает сообщение о решении проверки."""
        return CHECK_MESSAGES[self.verdict]


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str = Field(min_length=1)
    description: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)


class ReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1)
    remarks: list[Finding]
    errors: list[Finding]
    recommendations: list[str]


class CombinedReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal: ReviewResult
    accounting: ReviewResult


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""
