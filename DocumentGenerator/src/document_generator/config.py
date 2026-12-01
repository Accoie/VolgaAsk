import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from volgaask_document_templates import __file__ as templates_file


@dataclass(frozen=True)
class Settings:
    templates_dir: Path = Path(templates_file).parent
    output_dir: Path = Path("output")

    @classmethod
    def from_env(cls) -> "Settings":
        """Читает настройки приложения."""
        load_dotenv(Path.cwd() / ".env")
        return cls(
            output_dir=Path(os.getenv("DOCUMENT_OUTPUT_DIR", "output")),
        )
