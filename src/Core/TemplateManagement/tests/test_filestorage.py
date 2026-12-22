import pytest

from template_management.template_file_storage import read_file, save_file


def test_saves_and_reuses_identical_file(monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setenv("TEMPLATE_STORAGE_ROOT", str(tmp_path))
    content = b"template content"

    # Act
    first_key = save_file(content)
    second_key = save_file(content)

    # Assert
    assert first_key == second_key
    assert read_file(first_key) == content
    assert [file.name for file in tmp_path.iterdir()] == [first_key]


def test_rejects_paths_as_file_keys(monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setenv("TEMPLATE_STORAGE_ROOT", str(tmp_path))

    # Act & Assert
    with pytest.raises(ValueError):
        read_file("../outside")
