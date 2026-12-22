import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = (PROJECT_ROOT / "../../../storage").resolve()


class PathsConfig:
    """Все пути к данным проекта."""
    MODELS = Path(os.getenv("LOCAL_MODELS_DIR", STORAGE_ROOT / "models"))


class ModelsConfig:
    """Все имена моделей."""
    RERANKER = "sshalimov04/ru-reranker-edge-150m"
