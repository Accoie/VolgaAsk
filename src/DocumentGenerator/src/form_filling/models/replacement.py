from pydantic import BaseModel, ConfigDict


class Replacement(BaseModel):
    """Точечная замена в текущем значении поля."""

    model_config = ConfigDict(extra="forbid", strict=True)
    key: str
    old: str
    new: str
