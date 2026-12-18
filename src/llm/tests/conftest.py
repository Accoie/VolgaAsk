import pytest


@pytest.fixture(autouse=True)
def model_environment(monkeypatch):
    monkeypatch.setenv("VOLGATECH_MODEL", "mock-model")
