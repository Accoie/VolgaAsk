from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from . import messages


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
            raise ValueError(messages.DUPLICATE_FIELD)
        if self.updates and self.action not in {"accept_template", "update"}:
            raise ValueError(messages.UPDATES_NOT_ALLOWED)
        if self.replacements and self.action != "update":
            raise ValueError(messages.REPLACEMENTS_NOT_ALLOWED)
        if self.restore_fields and self.action != "restore":
            raise ValueError(messages.RESTORE_NOT_ALLOWED)
        return self
