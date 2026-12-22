import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STORAGE_ROOT = (ROOT / "../../../storage").resolve()


class PathsConfig:
    """Пути к локальным моделям индексатора."""

    MODELS = Path(os.getenv("INDEXER_MODELS_DIR", STORAGE_ROOT / "models"))


class ModelsConfig:
    """Модель для разбиения текста."""

    TOKENIZER = "sergeyzh/rubert-tiny-sts-v2"
