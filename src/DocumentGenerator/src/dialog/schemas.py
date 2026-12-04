from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class Replacement(BaseModel):
    """Точечная замена в текущем значении поля."""

    model_config = ConfigDict(extra="forbid", strict=True)
    key: str
    old: str
    new: str


class DialogDecision(BaseModel):
    """Действие пользователя и данные для его исполнения."""

    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["accept_template", "update", "restore", "reply", "generate", "cancel"]
    updates: dict[str, str]
    replacements: list[Replacement]
    restore_fields: list[str]
    reply: str
    document_request: str = ""
    question_key: str = ""
    question: str = ""

    @model_validator(mode="after")
    def check_operations(self):
        """Исключает противоречивые операции в одном решении."""
        keys = [*self.updates, *(edit.key for edit in self.replacements), *self.restore_fields]
        if len(keys) != len(set(keys)):
            raise ValueError("Поле указано несколько раз.")
        if self.updates and self.action not in {"accept_template", "update"}:
            raise ValueError("Действие не допускает заполнения полей.")
        if self.replacements and self.action != "update":
            raise ValueError("Действие не допускает замен.")
        if self.restore_fields and self.action != "restore":
            raise ValueError("Действие не допускает восстановления.")
        return self
