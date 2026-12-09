from pydantic import BaseModel, Field


class Edit(BaseModel):
    paragraph: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    component: str | None = None
    text: str = Field(default="", max_length=4000)
    delete_paragraph: bool = Field(default=False, alias="deleteParagraph")
