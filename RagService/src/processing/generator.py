import re
from datetime import date
from typing import AsyncGenerator
from pathlib import Path
from llm.volgatech import VolgatechProvider

PROMPTS_DIR = Path(__file__).parent / "prompts"
WORD_END = re.compile(r"\s+")
LANGUAGE_ARTIFACT = re.compile(
    r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\U00020000-\U000323af]"
    r"|[А-Яа-яЁё][A-Za-z]|[A-Za-z][А-Яа-яЁё]"
)
EMPTY_ANSWER = "Не удалось сформировать ответ. Попробуй уточнить вопрос."

class Generator:
    def __init__(self, client: VolgatechProvider):
        self.client = client

        prompt_path = PROMPTS_DIR / "prompt.txt"
        if not prompt_path.exists():
            raise FileNotFoundError(f"Файл промпта не найден: {prompt_path}")
        
        self.system_prompt_template = prompt_path.read_text(encoding="utf-8")

    def _messages(self, question: str, contexts: list[str], history: str = "") -> list[dict[str, str]]:
        """Передаёт правила модели отдельно от контекста и вопроса."""
        context = "\n\n---\n\n".join(contexts)
        conversation = f"ПРЕДЫДУЩИЙ РАЗГОВОР (для понимания вопроса):\n{history}\n\n" if history else ""
        return [
            {"role": "system", "content": f"{self.system_prompt_template}\nСегодня {date.today().isoformat()}."},
            {"role": "user", "content": f"{conversation}КОНТЕКСТ ИЗ ДОКУМЕНТОВ:\n{context}\n\nТЕКУЩИЙ ВОПРОС:\n{question}"},
        ]

    async def generate_stream(self, question: str, contexts: list[str], history: str = "") -> AsyncGenerator[str, None]:
        """Генерирует ответ потоком."""
        stream = self.client.stream(self._messages(question, contexts, history))
        pending = ""
        sent = False
        async for chunk in stream:
            pending += chunk
            start = 0
            for boundary in WORD_END.finditer(pending):
                part = pending[start:boundary.end()]
                if (sent or part.strip()) and not LANGUAGE_ARTIFACT.search(part):
                    yield part
                    sent = True
                start = boundary.end()
            pending = pending[start:]
        if pending.strip() and not LANGUAGE_ARTIFACT.search(pending):
            yield pending
        elif not sent:
            yield EMPTY_ANSWER

    async def generate(self, question: str, contexts: list[str]) -> str:
        """Собирает ответ целиком."""
        return "".join([part async for part in self.generate_stream(question, contexts)])
