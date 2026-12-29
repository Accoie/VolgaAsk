"""Зависимости и способы запуска тестов Core."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    shared: tuple[str, ...] = ()
    extras: str = "test"
    test_packages: tuple[str, ...] = ()
    cpu_torch: bool = False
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
    "DocumentActualizer": Module(
        shared=("KnowledgeDatabase",),
        test_packages=("requests", "beautifulsoup4", "fastapi"),
        use_unittest=True,
    ),
    "DocumentGenerator": Module(shared=("LLM", "TemplateContracts"), extras="api,test"),
    "DocumentIndexer": Module(shared=("KnowledgeDatabase", "LLM", "Messaging"), cpu_torch=True),
    "DocumentRecognizer": Module(shared=("LLM", "TemplateContracts")),
    "DocumentReview": Module(shared=("LLM", "Messaging", "TemplateContracts")),
    "Embeddings": Module(
        shared=("LLM",), test_packages=("./Embeddings", "pytest"), cpu_torch=True,
    ),
    "IntentRouter": Module(shared=("LLM",)),
    "RagService": Module(shared=("KnowledgeDatabase", "LLM"), extras="dev", cpu_torch=True),
    "TemplateManagement": Module(shared=("LLM", "TemplateContracts"), extras="api,test"),
    "Shared/LLM": Module(),
    "Shared/Messaging": Module(),
    "Shared/TemplateContracts": Module(),
}
