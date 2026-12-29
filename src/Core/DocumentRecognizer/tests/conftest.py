import pytest


@pytest.fixture(autouse=True)
def catalog_environment(monkeypatch):
    monkeypatch.setenv("TEMPLATE_URL", "http://templates.test")
