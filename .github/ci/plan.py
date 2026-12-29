"""Выбирает проверки по разнице между двумя ревизиями Git."""
import json
import os
import subprocess
from pathlib import PurePosixPath

# Библиотеки без собственных тестов проверяются всеми их потребителями.
DEPENDENCIES = {
    "DocumentActualizer": ["KnowledgeDatabase"],
    "DocumentGenerator": ["LLM", "TemplateContracts"],
    "DocumentIndexer": ["KnowledgeDatabase", "LLM", "Messaging"],
    "DocumentRecognizer": ["LLM", "TemplateContracts"],
    "DocumentReview": ["LLM", "Messaging", "TemplateContracts"],
    "Embeddings": ["LLM"],
    "IntentRouter": ["LLM"],
    "RagService": ["KnowledgeDatabase", "LLM"],
    "TemplateManagement": ["LLM", "TemplateContracts"],
    "Shared/LLM": [],
    "Shared/Messaging": [],
    "Shared/TemplateContracts": [],
}


def changed_paths(base: str) -> list[str] | None:
    if not base or not base.strip("0"):
        return None
    diff = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", "-z", base, "HEAD"],
        capture_output=True,
    )
    if diff.returncode:
        # После force push исходная ревизия может быть недоступна.
        return None
    return os.fsdecode(diff.stdout).split("\0")[:-1]


def select_checks(paths: list[str] | None) -> dict:
    full = paths is None or any(path.startswith(".github/") for path in paths)
    files = [path for path in paths or [] if not path.endswith(".md")]
    checks = {
        "backend": full or any(path.startswith("src/Backend/") for path in files),
        "frontend": full or any(path.startswith("src/Frontend/") for path in files),
        "docker": full or any(is_docker_file(path) for path in files),
    }
    modules = []
    for module, dependencies in DEPENDENCIES.items():
        folders = [module] + [f"Shared/{name}" for name in dependencies]
        prefixes = tuple(f"src/Core/{folder}/" for folder in folders)
        if full or any(path.startswith(prefixes) for path in files):
            modules.append({"module": module, "shared": dependencies})
    return {**checks, "core": modules}


def is_docker_file(path: str) -> bool:
    if path.startswith(("src/env/", "src/Nginx/")):
        return True
    return PurePosixPath(path).name in {"Dockerfile", ".dockerignore", "docker-compose.yml", ".env.example"}


if __name__ == "__main__":
    paths = None if os.environ["FULL"] == "true" else changed_paths(os.environ["BASE"])
    for key, value in select_checks(paths).items():
        print(f"{key}={json.dumps(value, separators=(',', ':'))}")
