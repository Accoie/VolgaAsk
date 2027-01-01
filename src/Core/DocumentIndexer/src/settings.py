from pathlib import Path

from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

ROOT = Path(__file__).resolve().parents[1]
STORAGE_ROOT = (ROOT / "../../../storage").resolve()


class IndexerOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="INDEXER_", frozen=True)

    models_dir: Path = STORAGE_ROOT / "models"
    schema_ready_file: Path | None = None


class ModelsConfig:
    """Модель для разбиения текста."""

    TOKENIZER = "sergeyzh/rubert-tiny-sts-v2"
