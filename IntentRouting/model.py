from collections.abc import Callable


Predictor = Callable[[str, str, dict], dict]


class ModelUnavailable(Exception):
    """Модель выбора сценария недоступна."""
