class MissingRecord(Exception):
    """Бланк или компонент недоступен."""


class EditConflict(Exception):
    """Правка несовместима с текущей редакцией."""


class InvalidEdit(Exception):
    """Изменения не прошли проверку."""


class PortalUnavailable(Exception):
    """Каталог или исходный файл недоступны."""
