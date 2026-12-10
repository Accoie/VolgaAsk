class DocumentError(Exception):
    """Ошибка с сообщением для пользователя."""


class FieldError(DocumentError):
    """Некорректное значение поля."""
