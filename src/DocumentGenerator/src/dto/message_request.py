from enum import StrEnum

from pydantic import BaseModel

from ..form_filling.models import DialogSession


class MessageMode(StrEnum):
    START = "start"
    CONTINUE = "continue"
    REVISE = "revise"


class Message(BaseModel):
    question: str
    session: DialogSession | None = None
    mode: MessageMode = MessageMode.CONTINUE
    template_id: str | None = None
