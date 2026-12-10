from ...errors import ProviderError
from template_management.template_models import DocumentTemplate
from .. import messages
from ..models import DialogSession


class RestoreHandler:
    @staticmethod
    def apply_action(session: DialogSession, template: DocumentTemplate, keys: list[str]) -> None:
        """Восстанавливает последний шаг или последнее изменение каждого названного поля."""
        if set(keys) - {field.key for field in template.fields}:
            raise ProviderError(messages.UNKNOWN_RESTORE_FIELD)
        if not session.changes:
            return

        for key in keys or list(session.changes[-1]):
            for change in reversed(session.changes):
                if key not in change:
                    continue
                previous_value = change.pop(key)
                if previous_value is None:
                    session.values.pop(key, None)
                else:
                    session.values[key] = previous_value
                break
        session.changes = [change for change in session.changes if change]
