from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[1]
STORAGE_ROOT = (ROOT / "../../../storage").resolve()


class ModelOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INDEXER_", frozen=True)

    models_dir: Path = STORAGE_ROOT / "models"


class ModelsConfig:
    """Модель для разбиения текста."""

    TOKENIZER = "sergeyzh/rubert-tiny-sts-v2"
