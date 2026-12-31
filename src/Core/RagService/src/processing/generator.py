import re
from collections.abc import AsyncGenerator, AsyncIterator
from datetime import date
from pathlib import Path
from typing import Protocol

from llm.conversation import ASSISTANT_GUIDE, HistoryEntry

from .instructions import DIALOGUE_RULES, PLAIN_LANGUAGE

PROMPTS_DIR = Path(__file__).parent / "prompts"
WORD_END = re.compile(r"\s+")
EMPTY_ANSWER = "Не удалось сформировать ответ. Пожалуйста, уточните вопрос."


class StreamingProvider(Protocol):
    def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]: ...


def _history_messages(history: list[HistoryEntry]) -> list[dict[str, str]]:
    messages = []
    for turn in history:
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": turn.answer})
    return messages


class AnswerGenerator:
    def __init__(self, client: StreamingProvider):
        self.client = client

        prompt_path = PROMPTS_DIR / "prompt.txt"
        if not prompt_path.exists():
            raise FileNotFoundError(f"Файл промпта не найден: {prompt_path}")

        self.system_prompt_template = prompt_path.read_text(encoding="utf-8")

    def _messages(
        self, question: str, contexts: list[str], history: list[HistoryEntry] | None = None, *, instruction: str = ""
    ) -> list[dict[str, str]]:
        """Передаёт правила модели отдельно от контекста и вопроса."""
        context = "\n\n---\n\n".join(f"[[{source_number}]] {text}" for source_number, text in enumerate(contexts, 1))
        rules = f"{DIALOGUE_RULES}\n{instruction}" if instruction else self.system_prompt_template
        system = f"{ASSISTANT_GUIDE}\n{rules}\n{PLAIN_LANGUAGE}\nСегодня {date.today().isoformat()}."
        messages = [{"role": "system", "content": system}]
        messages.extend(_history_messages(history or []))

        current = f"КОНТЕКСТ ИЗ ДОКУМЕНТОВ:\n{context}\n\nТЕКУЩИЙ ВОПРОС:\n{question}"
        messages.append({"role": "user", "content": current})
        return messages

    async def generate_stream(
        self, question: str, contexts: list[str], history: list[HistoryEntry] | None = None, *, instruction: str = ""
    ) -> AsyncGenerator[str, None]:
        """Генерирует ответ потоком."""
        stream = self.client.stream(self._messages(question, contexts, history, instruction=instruction))
        pending_text = ""
        has_answer = False
        async for chunk in stream:
            pending_text += chunk
            word_start = 0
            for boundary in WORD_END.finditer(pending_text):
                word_end = boundary.end()
                word = pending_text[word_start:word_end]
                word_start = word_end
                can_emit = has_answer or bool(word.strip())
                if can_emit:
                    yield word
                    has_answer = True
            pending_text = pending_text[word_start:]
        if pending_text.strip():
            yield pending_text
        elif not has_answer:
            yield EMPTY_ANSWER

    async def generate(self, question: str, contexts: list[str]) -> str:
        """Собирает ответ целиком."""
        return "".join([part async for part in self.generate_stream(question, contexts)])
