import logging

from ..errors import DocumentError
from ..templates.schemas import DocumentTemplate, FieldValue
from ..templates.word import WordForm
from .validator import FieldValidator

logger = logging.getLogger(__name__)


class DocumentRenderer:
    def render(self, template: DocumentTemplate, values: dict[str, FieldValue]) -> bytes:
        """Заполняет бланк и возвращает готовый DOCX."""
        substitutions = FieldValidator.prepare_docx_substitutions(template, values)
        try:
            if template.content is None:
                raise ValueError("Шаблон не содержит DOCX.")
            form = WordForm(template.content)
            form.fill(substitutions, {field.key: field.caption for field in template.fields})
            return form.serialize()
        except Exception as error:
            logger.error("Ошибка рендеринга %s: %s", template.id, type(error).__name__)
            raise DocumentError("Не удалось создать DOCX. Проверь бланк.") from None
