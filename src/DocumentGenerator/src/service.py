from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError, VolgatechProvider

from .config import Settings
from .dialog.agent import DialogAgent
from .dialog.manager import DialogManager
from .dialog.session import DialogSession
from .errors import DocumentError
from .rendering.renderer import DocumentRenderer
from .templates.database import DbRegistry
from .templates.resolver import TemplateResolver
from .templates.schemas import TemplateChoice


class DocumentGenerator:
    def __init__(self, settings: Settings | None = None, provider: BaseLLMProvider | None = None):
        """Собирает сервис генерации документов."""
        settings = settings or Settings.from_env()
        provider = provider if provider is not None else VolgatechProvider()
        self.registry = DbRegistry()
        self._manager = DialogManager(
            self.registry, TemplateResolver(self.registry, provider),
            DialogAgent(provider), DocumentRenderer(settings.output_dir),
        )

    def advance(self, session: DialogSession, message: str, *, revise: bool = False,
                suggested: TemplateChoice | None = None) -> None:
        """Продолжает сохранённый диалог."""
        try:
            self._manager.handle(session, message, suggested, revise=revise)
        except (DocumentError, VolgatechError) as error:
            session.message = str(error)
