from dataclasses import dataclass
from enum import StrEnum


class DocumentState(StrEnum):
    AWAITING_DOCUMENT = "AWAITING_DOCUMENT"
    AWAITING_TEMPLATE_CONFIRMATION = "AWAITING_TEMPLATE_CONFIRMATION"
    COLLECTING_DATA = "COLLECTING_DATA"
    AWAITING_GENERATION_CONFIRMATION = "AWAITING_GENERATION_CONFIRMATION"
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"

    @classmethod
    def _missing_(cls, value):
        if not isinstance(value, str):
            return None
        return {
            "IDLE": cls.AWAITING_DOCUMENT,
            "TEMPLATE_SUGGESTED": cls.AWAITING_TEMPLATE_CONFIRMATION,
            "REVIEW": cls.AWAITING_GENERATION_CONFIRMATION,
        }.get(value)


class ChatMode(StrEnum):
    AUTO = "auto"
    DOCUMENT = "document"
    QUESTION = "question"
    REVISE = "revise"


class ChatChoice(StrEnum):
    DOCUMENT = "document"
    QUESTION = "question"


class GeneratorMode(StrEnum):
    START = "start"
    CONTINUE = "continue"
    REVISE = "revise"


@dataclass(frozen=True)
class PublishedTemplate:
    id: str
    title: str
    description: str
    aliases: list[str]


@dataclass(frozen=True)
class Draft:
    document: dict | None = None
    routing_question: str = ""
    paused: bool = False

    @classmethod
    def load(cls, stored: dict | None):
        """Читает состояние чата, включая черновики прежнего формата."""
        if not stored:
            return cls()
        pending = stored.get("routing_question") or ""
        paused = bool(stored.get("paused"))
        if "document" in stored:
            document = stored["document"]
        else:
            document = {key: value for key, value in stored.items() if key not in {"routing_question", "paused"}}
        if document:
            document = {key: value for key, value in document.items() if key not in {"candidates", "output_path"}}
            if document.get("state") is not None:
                document["state"] = DocumentState(document["state"])
        if pending and document and document.get("state") == DocumentState.AWAITING_DOCUMENT and not document.get("template_id"):
            document = None
        return cls(document, pending, paused)

    def save(self) -> dict | None:
        """Возвращает снимок для существующего поля черновика."""
        if not self.document and not self.routing_question:
            return None
        return {"document": self.document, "routing_question": self.routing_question, "paused": self.paused}

    @property
    def state(self) -> DocumentState:
        return DocumentState((self.document or {}).get("state", DocumentState.AWAITING_DOCUMENT))

    @property
    def template_id(self) -> str | None:
        return (self.document or {}).get("template_id")

    @property
    def message(self) -> str:
        return (self.document or {}).get("message", "")

@dataclass(frozen=True)
class Message:
    question: str
    session: Draft
    mode: ChatMode = ChatMode.AUTO
    previous: dict | None = None
    history: str = ""
    choice: ChatChoice | None = None
