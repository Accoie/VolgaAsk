"""Исключения провайдеров языковых моделей."""


class VolgatechError(ValueError):
    """Ошибка обращения к модели Волгатеха."""


class VolgatechTimeoutError(VolgatechError):
    """Истекло время ожидания модели Волгатеха."""


class VolgatechInvalidResponseError(VolgatechError):
    """Модель вернула ответ в неожиданном формате."""


class GigaChatError(Exception):
    """Ошибка API GigaChat."""
