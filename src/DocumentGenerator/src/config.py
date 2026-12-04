import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    output_dir: Path = Path("output")

    @classmethod
    def from_env(cls) -> "Settings":
        """Читает настройки приложения."""
        load_dotenv(Path.cwd() / ".env")
        return cls(
            output_dir=Path(os.getenv("DOCUMENT_OUTPUT_DIR", "output")),
        )
