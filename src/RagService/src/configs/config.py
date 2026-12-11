import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class PathsConfig:
    """Все пути к данным проекта."""
    MODELS = Path(os.getenv("LOCAL_MODELS_DIR", PROJECT_ROOT.parent.parent / "storage" / "models"))


class ModelsConfig:
    """Все имена моделей."""
    EMBEDDER = "deepvk/USER2-base"
    RERANKER = "sshalimov04/ru-reranker-edge-150m"
