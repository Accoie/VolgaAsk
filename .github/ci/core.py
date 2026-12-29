"""Запуск из корня проекта, например python .github/ci/core.py test DocumentReview."""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from core_modules import MODULES

CORE = Path(__file__).resolve().parents[2] / "src/Core"


def install_dependencies(name: str) -> None:
    module = MODULES[name]
    pip = [sys.executable, "-m", "pip", "install"]
    if module.cpu_torch:
        cpu_packages = ["torch", "torchvision", "--index-url", "https://download.pytorch.org/whl/cpu"]
        subprocess.run(pip + cpu_packages, cwd=CORE, check=True)
    subprocess.run(pip + module.packages(name), cwd=CORE, check=True)


def typecheck(name: str) -> None:
    directory = CORE / name
    sources = subprocess.check_output(
        ["git", "ls-files", "-z", "*.py"], cwd=directory, text=True,
    ).split("\0")[:-1]
    if not sources:
        raise ValueError(f"В модуле {name} не найдены Python-файлы")
    # В этих библиотеках нет собственных тестовых заданий в матрице.
    for package in MODULES[name].shared_packages:
        if f"Shared/{package}" not in MODULES:
            sources.extend(str(path) for path in (CORE / "Shared" / package).glob("*.py"))
    npx = shutil.which("npx") or "npx"
    command = [npx, "--yes", "pyright@1.1.414", "--warnings", "--pythonpath", sys.executable]
    subprocess.run([*command, *sources], cwd=directory, check=True)


def run_tests(name: str) -> None:
    environment = os.environ.copy()
    if MODULES[name].use_unittest:
        existing = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = "src" + os.pathsep + existing if existing else "src"
        command = ["unittest", "discover", "-s", "tests", "-q"]
    else:
        command = ["pytest", "-q", "tests"]
    subprocess.run([sys.executable, "-m", *command], cwd=CORE / name, env=environment, check=True)


if __name__ == "__main__":
    actions = {"install": install_dependencies, "typecheck": typecheck, "test": run_tests}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    parser.add_argument("module", choices=MODULES)
    args = parser.parse_args()
    actions[args.action](args.module)
