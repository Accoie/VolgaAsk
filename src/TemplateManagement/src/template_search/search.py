from pydantic import BaseModel
from sqlalchemy import select

from ..models import Form, sessions
from ..template_models import TemplateChoice
from .embeddings import QUERY_PROMPT, embedding_model
from .indexer import TemplateTitleEmbedding

TEMPLATE_SEARCH_LIMIT = 5


class TemplateCandidate(BaseModel):
    id: str
    revision: int
    title: str
    description: str
    aliases: list[str]

    def published_choice(self) -> TemplateChoice:
        """Представляет найденную редакцию в формате диалогового каталога."""
        template_id = self.id
        if self.revision != 1:
            template_id = f"{template_id}__v{self.revision}"
        return TemplateChoice(id=template_id, title=self.title, description=self.description, aliases=self.aliases)


class TemplateSearch:
    def search(self, query: str, *, limit: int = TEMPLATE_SEARCH_LIMIT) -> list[TemplateCandidate]:
        """Возвращает ближайшие опубликованные шаблоны по косинусному расстоянию."""
        if not query.strip() or limit <= 0:
            return []

        query_embedding = embedding_model().encode(query, prompt_name=QUERY_PROMPT).tolist()
        distance = TemplateTitleEmbedding.embedding.cosine_distance(query_embedding)
        candidates = (
            select(Form.id, Form.revision, Form.title, Form.description, Form.aliases)
            .join(TemplateTitleEmbedding, TemplateTitleEmbedding.template_id == Form.id)
            .where(Form.revision > 0, Form.deleted_at.is_(None), TemplateTitleEmbedding.title == Form.title)
            .order_by(distance, Form.id)
            .limit(limit)
        )
        with sessions().begin() as db:
            return [TemplateCandidate.model_validate(row) for row in db.execute(candidates).mappings()]
