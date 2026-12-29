from dotenv import load_dotenv
from llm import load_local_environment


def load_review_environment() -> None:
    """Загружает локальные настройки до создания обоих клиентов."""
    directory = load_local_environment()
    load_dotenv(directory / "Core/DocumentReview/.env", override=False)
