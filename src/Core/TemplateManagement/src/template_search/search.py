from sqlalchemy import select

from ..models import Form, sessions
from template_contracts.catalog import TemplateCandidate
from llm.embeddings import Embedder
from .indexer import TemplateTitleEmbedding

TEMPLATE_SEARCH_LIMIT = 5


class TemplateSearch:
    def search(self, query: str, *, limit: int = TEMPLATE_SEARCH_LIMIT) -> list[TemplateCandidate]:
        """Возвращает ближайшие опубликованные шаблоны по косинусному расстоянию."""
        if not query.strip() or limit <= 0:
            return []

        query_embedding = Embedder().embed_text(query)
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
