"""Зависимости и способы запуска тестов Core."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    shared: tuple[str, ...] = ()
    extras: str = "test"
    test_packages: tuple[str, ...] = ()
    use_unittest: bool = False

    @property
    def shared_packages(self) -> tuple[str, ...]:
        return ("Settings", *self.shared)

    def packages(self, name: str) -> list[str]:
        shared = [f"./Shared/{library}" for library in self.shared_packages]
        if self.test_packages:
            return [*shared, *self.test_packages]
        return [*shared, f"./{name}[{self.extras}]"]


MODULES = {
    "ChatService": Module(shared=("LLM",)),
    "DocumentActualizer": Module(
        shared=("KnowledgeDatabase",),
        test_packages=("requests", "beautifulsoup4", "fastapi"),
        use_unittest=True,
    ),
    "DocumentGenerator": Module(shared=("LLM", "TemplateContracts"), extras="api,test"),
    "DocumentIndexer": Module(shared=("KnowledgeDatabase", "LLM", "Messaging")),
    "DocumentRecognizer": Module(shared=("LLM", "TemplateContracts")),
    "DocumentReview": Module(shared=("LLM", "Messaging", "TemplateContracts")),
    "Embeddings": Module(shared=("LLM",)),
    "IntentRouter": Module(shared=("LLM",)),
    "RagService": Module(shared=("KnowledgeDatabase", "LLM"), extras="dev"),
    "TemplateManagement": Module(shared=("LLM", "TemplateContracts"), extras="api,test"),
    "Shared/LLM": Module(),
    "Shared/Messaging": Module(),
    "Shared/TemplateContracts": Module(),
}
