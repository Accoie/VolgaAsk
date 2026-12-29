import pytest
from llm.embeddings import EmbeddingsOptions
from llm.volgatech import VolgatechOptions, VolgatechProvider
from pydantic import HttpUrl, SecretStr, ValidationError


@pytest.mark.parametrize(
    ("variable", "settings"),
    [
        ("VOLGATECH_BASE_URL", VolgatechOptions),
        ("EMBEDDINGS_URL", EmbeddingsOptions),
    ],
)
def test_service_url_is_required(monkeypatch, variable, settings):
    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValidationError) as error:
        settings.from_environment()
    assert error.value.errors()[0]["type"] == "missing"


def test_api_endpoint_uses_configured_base_path(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://model.test/custom/")
    assert VolgatechProvider().endpoint == "https://model.test/custom/chat/completions"


def test_injected_settings_take_precedence_over_environment(monkeypatch):
    monkeypatch.setenv("VOLGATECH_MODEL", "environment-model")
    options = VolgatechOptions(
        base_url=HttpUrl("https://custom.test"), model="custom-model", api_key=SecretStr("private-value")
    )
    provider = VolgatechProvider(options=options)

    assert provider.endpoint == "https://custom.test/chat/completions"
    assert provider.model == "custom-model"
    assert "private-value" not in repr(options)


def test_invalid_api_endpoint_does_not_expose_key(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "invalid")
    monkeypatch.setenv("VOLGATECH_API_KEY", "private-value")

    with pytest.raises(ValidationError, match="base_url") as error:
        VolgatechOptions.from_environment()
    assert "private-value" not in str(error.value)


def test_environment_changes_do_not_affect_existing_options(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://first.test")
    first = VolgatechOptions.from_environment()
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://second.test")
    second = VolgatechOptions.from_environment()

    assert first.base_url.host == "first.test"
    assert second.base_url.host == "second.test"
