from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..templates.schemas import FieldValue
from . import messages
from .session import DialogState


class DialogAction(StrEnum):
    ACCEPT_TEMPLATE = "accept_template"
    UPDATE = "update"
    RESTORE = "restore"
    REPLY = "reply"
    GENERATE = "generate"
    CANCEL = "cancel"


class Replacement(BaseModel):
    """Точечная замена в текущем значении поля."""

    model_config = ConfigDict(extra="forbid", strict=True)
    key: str
    old: str
    new: str


class DialogDecision(BaseModel):
    """Действие пользователя и данные для его исполнения."""

    model_config = ConfigDict(extra="forbid", strict=True)
    action: DialogAction = Field(strict=False)
    updates: dict[str, FieldValue]
    evidence: dict[str, str] = Field(default_factory=dict)
    replacements: list[Replacement]
    restore_fields: list[str]
    reply: str
    reply_state: DialogState = Field(strict=False)
    document_request: str = ""
    question_key: str = ""

    @model_validator(mode="after")
    def check_operations(self):
        """Исключает противоречивые операции в одном решении."""
        keys = [*self.updates, *(edit.key for edit in self.replacements), *self.restore_fields]
        if len(keys) != len(set(keys)):
            raise ValueError(messages.DUPLICATE_FIELD)
        if self.evidence.keys() - self.updates.keys():
            raise ValueError(messages.UNVERIFIED_UPDATE)
        if self.updates and self.action not in {DialogAction.ACCEPT_TEMPLATE, DialogAction.UPDATE}:
            raise ValueError(messages.UPDATES_NOT_ALLOWED)
        if self.replacements and self.action != DialogAction.UPDATE:
            raise ValueError(messages.REPLACEMENTS_NOT_ALLOWED)
        if self.restore_fields and self.action != DialogAction.RESTORE:
            raise ValueError(messages.RESTORE_NOT_ALLOWED)
        return self
