"""Запуск из корня проекта, например python .github/ci/core.py test DocumentReview."""
import argparse
import os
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
    actions = {"install": install_dependencies, "test": run_tests}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    parser.add_argument("module", choices=MODULES)
    args = parser.parse_args()
    actions[args.action](args.module)
