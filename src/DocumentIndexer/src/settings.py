import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PathsConfig:
    """Пути к локальным моделям индексатора."""

    MODELS = Path(os.getenv("INDEXER_MODELS_DIR", ROOT.parent.parent / "storage" / "models"))


class ModelsConfig:
    """Модели разбиения текста и записи в поисковый индекс."""

    EMBEDDER = "deepvk/USER2-base"
    TOKENIZER = "sergeyzh/rubert-tiny-sts-v2"
