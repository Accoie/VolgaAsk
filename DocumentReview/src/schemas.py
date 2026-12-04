from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool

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


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""
