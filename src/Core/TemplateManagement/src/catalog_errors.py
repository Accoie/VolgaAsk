class MissingRecordError(Exception):
    """Бланк или компонент недоступен."""


class EditConflictError(Exception):
    """Правка несовместима с текущей редакцией."""


class InvalidEditError(Exception):
    """Изменения не прошли проверку."""


class PortalUnavailableError(Exception):
    """Каталог или исходный файл недоступны."""
