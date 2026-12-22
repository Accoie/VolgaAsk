"""Журнал готовых отчётов для повторной доставки через RabbitMQ."""
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from time import time

from .schemas import ReviewCommand, ReviewResult


RESULT_RETENTION = timedelta(days=1)


class ReviewRequestMismatchError(ValueError):
    """Идентификатор уже использован для другой команды."""


class ReviewResultRepository:
    """Сохраняет только результат, без исходника и запроса к модели."""

    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS reports (
                request_id TEXT PRIMARY KEY, allow_external INTEGER NOT NULL,
                result TEXT NOT NULL, published_at REAL
            )""")

    def find_review_result(self, command: ReviewCommand) -> ReviewResult | None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM reports WHERE published_at < ?", (time() - RESULT_RETENTION.total_seconds(),))
            row = db.execute("SELECT allow_external, result FROM reports WHERE request_id = ?",
                             (str(command.message_id),)).fetchone()
        if row is None:
            return None
        permission, payload = row
        result = ReviewResult.model_validate_json(payload)
        if permission != command.allow_external or result.request_id != command.message_id:
            raise ReviewRequestMismatchError("Команда не соответствует сохранённой проверке.")
        if (result.chat_id, result.file_id, result.turn_id) != (command.chat_id, command.file_id, command.turn_id):
            raise ReviewRequestMismatchError("Изменились реквизиты документа.")
        return result

    def save_review_result(self, command: ReviewCommand, result: ReviewResult) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO reports VALUES (?, ?, ?, NULL)",
                       (str(command.message_id), command.allow_external, result.model_dump_json()))

    def mark_published(self, result: ReviewResult) -> None:
        """Срок хранения отсчитывается только после подтверждения брокера."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE reports SET published_at = ? WHERE request_id = ?",
                       (time(), str(result.request_id)))
