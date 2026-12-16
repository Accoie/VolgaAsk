from template_contracts.errors import DocumentError as DocumentError
from template_contracts.errors import FieldError as FieldError


class ProviderError(DocumentError):
    """Ошибка обращения к языковой модели."""
