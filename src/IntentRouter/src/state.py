from dataclasses import dataclass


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
        if document and "candidates" in document:
            document = {key: value for key, value in document.items() if key != "candidates"}
        if pending and document and document.get("state") == "IDLE" and not document.get("template_id"):
            document = None
        return cls(document, pending, paused)

    def save(self) -> dict | None:
        """Возвращает снимок для существующего поля черновика."""
        if not self.document and not self.routing_question:
            return None
        return {"document": self.document, "routing_question": self.routing_question, "paused": self.paused}

    @property
    def state(self) -> str:
        return (self.document or {}).get("state", "IDLE")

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
    mode: str = "auto"
    previous: dict | None = None
    history: str = ""
    choice: str | None = None
