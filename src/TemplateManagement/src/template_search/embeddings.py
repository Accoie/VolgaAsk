import os
from functools import cache
from pathlib import Path

EMBEDDING_MODEL = "deepvk/USER2-base"
EMBEDDING_DIMENSIONS = 768
QUERY_PROMPT = "search_query"
TITLE_PROMPT = "search_document"


@cache
def embedding_model():
    """Загружает ту же модель, что используется для поиска по базе знаний."""
    from sentence_transformers import SentenceTransformer

    local_model = os.getenv("TEMPLATE_EMBEDDING_MODEL_PATH")
    if local_model and (Path(local_model) / "modules.json").is_file():
        return SentenceTransformer(local_model, device="cpu", local_files_only=True)
    return SentenceTransformer(EMBEDDING_MODEL, device="cpu")
