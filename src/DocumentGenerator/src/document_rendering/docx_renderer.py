import logging

from template_management.docx_editor import DocxEditor
from template_management.template_models import DocumentTemplate, FieldValue
from ..errors import DocumentError
from template_management.field_validation import FieldValidator


logger = logging.getLogger(__name__)


class DocxRenderer:
    def render(self, template: DocumentTemplate, values: dict[str, FieldValue]) -> bytes:
        """Заполняет бланк и возвращает готовый DOCX."""
        substitutions = FieldValidator.prepare_docx_substitutions(template, values)
        try:
            if template.content is None:
                raise ValueError("Шаблон не содержит DOCX.")
            form = DocxEditor(template.content)
            form.fill(substitutions, {field.key: field.caption for field in template.fields})
            return form.serialize()
        except Exception as error:
            logger.error("Ошибка рендеринга %s: %s", template.id, type(error).__name__)
            raise DocumentError("Не удалось создать DOCX. Пожалуйста, проверьте бланк.") from None
