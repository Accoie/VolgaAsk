from enum import StrEnum

from pydantic import BaseModel

from ..form_filling.models import DialogSession


class MessageMode(StrEnum):
    START = "start"
    CONFIRM = "confirm"
    SELECT = "select"
    CONTINUE = "continue"
    REVISE = "revise"


class Message(BaseModel):
    question: str
    session: DialogSession | None = None
    profile: dict[str, str | int] | None = None
    mode: MessageMode = MessageMode.CONTINUE
