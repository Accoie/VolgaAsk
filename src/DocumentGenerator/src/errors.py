from template_management.errors import DocumentError as DocumentError
from template_management.errors import FieldError as FieldError


class ProviderError(DocumentError):
    """Ошибка обращения к языковой модели."""
