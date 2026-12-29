import logging

from sentence_transformers import CrossEncoder

from configs.config import ModelOptions

logger = logging.getLogger(__name__)


def load_cross_encoder(model_name: str) -> CrossEncoder:
    """Загружает локальный ранжировщик или сохраняет его при первом запуске."""
    path = ModelOptions.from_environment().models_dir / model_name.replace("/", "--")
    try:
        model = CrossEncoder(str(path), local_files_only=True)
        logger.info("Loaded from %s", path)
        return model
    except OSError:
        logger.warning("Not found at %s. Downloading '%s'...", path, model_name)

    model = CrossEncoder(model_name, local_files_only=False)
    path.mkdir(parents=True, exist_ok=True)
    model.save(str(path))
    logger.info("Saved to %s", path)
    return model
