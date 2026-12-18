from enum import StrEnum

from pydantic import BaseModel, Field

from ..form_filling.models import DialogSession


class MessageMode(StrEnum):
    START = "start"
    CONFIRM = "confirm"
    SELECT = "select"
    CONTINUE = "continue"
    REVISE = "revise"


class Message(BaseModel):
    question: str
    selected_template_id: str | None = Field(default=None, alias="selectedTemplateId")
    session: DialogSession | None = None
    profile: dict[str, str | int] | None = None
    mode: MessageMode = MessageMode.CONTINUE
