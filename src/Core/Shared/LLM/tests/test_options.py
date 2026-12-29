import pytest
from pydantic import SecretStr, ValidationError

from llm.embeddings import EmbeddingsOptions
from llm.volgatech import VolgatechOptions, VolgatechProvider


@pytest.mark.parametrize(("variable", "settings"), [
    ("VOLGATECH_BASE_URL", VolgatechOptions),
    ("EMBEDDINGS_URL", EmbeddingsOptions),
])
def test_service_url_is_required(monkeypatch, variable, settings):
    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValidationError) as error:
        settings()
    assert error.value.errors()[0]["type"] == "missing"


def test_api_endpoint_uses_configured_base_path(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://model.test/custom/")
    assert VolgatechProvider().endpoint == "https://model.test/custom/chat/completions"


def test_injected_settings_take_precedence_over_environment(monkeypatch):
    monkeypatch.setenv("VOLGATECH_MODEL", "environment-model")
    options = VolgatechOptions(model="custom-model", api_key=SecretStr("private-value"))
    provider = VolgatechProvider(options=options)

    assert provider.model == "custom-model"
    assert "private-value" not in repr(options)


def test_invalid_api_endpoint_does_not_expose_key(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "invalid")
    monkeypatch.setenv("VOLGATECH_API_KEY", "private-value")

    with pytest.raises(ValidationError, match="base_url") as error:
        VolgatechOptions.from_environment()
    assert "private-value" not in str(error.value)
