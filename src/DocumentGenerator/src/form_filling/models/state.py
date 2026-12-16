from enum import StrEnum


class DialogState(StrEnum):
    AWAITING_DOCUMENT = "AWAITING_DOCUMENT"
    COLLECTING_DATA = "COLLECTING_DATA"
    AWAITING_GENERATION_CONFIRMATION = "AWAITING_GENERATION_CONFIRMATION"
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"

    @classmethod
    def _missing_(cls, value):
        """Принимает состояния ранее сохранённых черновиков."""
        if not isinstance(value, str):
            return None
        return {
            "REVIEW": cls.AWAITING_GENERATION_CONFIRMATION,
        }.get(value)
