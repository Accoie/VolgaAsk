from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from template_management.template_models import FieldValue
from .. import messages
from .replacement import Replacement
from .state import DialogState


class DialogAction(StrEnum):
    ACCEPT_TEMPLATE = "accept_template"
    UPDATE = "update"
    RESTORE = "restore"
    REPLY = "reply"
    GENERATE = "generate"
    CANCEL = "cancel"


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
        replacement_keys = [replacement.key for replacement in self.replacements]
        keys = [*self.updates, *replacement_keys, *self.restore_fields]
        if len(keys) != len(set(keys)):
            raise ValueError("Поле указано несколько раз.")
        if self.evidence.keys() - self.updates.keys():
            raise ValueError(messages.UNVERIFIED_UPDATE)
        if self.updates and self.action not in {DialogAction.ACCEPT_TEMPLATE, DialogAction.UPDATE}:
            raise ValueError("Действие не допускает заполнения полей.")
        if self.replacements and self.action != DialogAction.UPDATE:
            raise ValueError("Действие не допускает замен.")
        if self.restore_fields and self.action != DialogAction.RESTORE:
            raise ValueError("Действие не допускает восстановления.")
        return self
