import pytest


@pytest.fixture(autouse=True)
def model_environment(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://model.test/api")
    monkeypatch.setenv("VOLGATECH_MODEL", "mock-model")
