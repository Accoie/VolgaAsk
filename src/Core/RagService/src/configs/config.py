from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = (PROJECT_ROOT / "../../../storage").resolve()


class ModelOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LOCAL_", frozen=True)

    models_dir: Path = STORAGE_ROOT / "models"


class ModelsConfig:
    """Все имена моделей."""
    RERANKER = "sshalimov04/ru-reranker-edge-150m"
