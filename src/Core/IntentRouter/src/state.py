from enum import StrEnum

from llm.conversation import HistoryEntry
from pydantic import BaseModel, Field


MAX_QUESTION_CHARS = 4000


class DocumentState(StrEnum):
    AWAITING_DOCUMENT = "AWAITING_DOCUMENT"
    COLLECTING_DATA = "COLLECTING_DATA"
    AWAITING_GENERATION_CONFIRMATION = "AWAITING_GENERATION_CONFIRMATION"
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"


class ChatMode(StrEnum):
    AUTO = "auto"
    DOCUMENT = "document"
    QUESTION = "question"
    REVISE = "revise"


class ChatChoice(StrEnum):
    DOCUMENT = "document"
    QUESTION = "question"


class IntentRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    mode: ChatMode = ChatMode.AUTO
    choice: ChatChoice | None = None
    history: list[HistoryEntry] = Field(default_factory=list)
    document_state: DocumentState | None = None
    document_message: str = ""
    paused: bool = False
    routing_question: str = ""
    has_previous_document: bool = False
