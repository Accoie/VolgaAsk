from pathlib import Path


def load_local_environment() -> Path:
    """Из корня репозитория читаем общий файл, из каталога сервиса — локальный."""
    from dotenv import load_dotenv

    directory = Path.cwd()
    if (directory / "src" / "docker-compose.yml").is_file():
        directory = directory / "src"
    load_dotenv(directory / ".env", override=False)
    return directory
