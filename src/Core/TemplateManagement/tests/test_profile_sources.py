from unittest.mock import Mock

import pytest
from template_contracts.template_models import FieldType
from template_management.catalog_errors import InvalidEditError
from template_management.component_service import build_field_definition
from template_management.models import Component, ProfileSource
from template_management.template_repository import list_bindings
from template_management.template_requests import ComponentInput, FieldSettings
from template_management.template_service import EditedForm


def test_choice_accepts_text_source():
    db = Mock()
    db.get.return_value = ProfileSource(key="study_form", type="string")
    settings = ComponentInput(label="Форма", type=FieldType.CHOICE, options=["очная"], profile_key="study_form")

    field = build_field_definition(db, {"key": "form"}, settings)

    assert field["profile_key"] == "study_form"


@pytest.mark.parametrize("source", [None, ProfileSource(key="birth_date", type="date")])
def test_unknown_or_incompatible_source_is_rejected(source):
    db = Mock()
    db.get.return_value = source
    settings = ComponentInput(label="Курс", type=FieldType.INTEGER, profile_key="birth_date")

    with pytest.raises(InvalidEditError):
        build_field_definition(db, {"key": "year"}, settings)


@pytest.mark.parametrize("selection", ["", None])
def test_template_can_disable_library_autofill(selection):
    existing = {"key": "contact", "type": "string", "profile_key": "phone"}
    change = FieldSettings(key="contact", label="Телефон", profile_key=selection)

    field = build_field_definition(Mock(), existing, change)

    assert field["profile_key"] is None
    assert existing["profile_key"] == "phone"


def test_omitting_source_keeps_previous_mapping():
    db = Mock()
    db.get.return_value = ProfileSource(key="phone", type="string")
    existing = {"key": "contact", "type": "string", "profile_key": "phone"}

    field = build_field_definition(db, existing, ComponentInput(label="Контакт"))

    assert field["profile_key"] == "phone"


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "phone"),
        ({"profile_key": "email"}, "email"),
        ({"profile_key": None}, None),
    ],
)
def test_published_template_resolves_library_source_and_overrides(overrides, expected):
    db = Mock()
    contact = Component(key="contact", definition={"key": "contact"}, profile_key="phone")
    db.execute.return_value = [(contact, overrides)]

    result = list_bindings(db, "application", 1)

    assert result[0]["field"]["profile_key"] == expected


def test_only_local_changes_override_shared_component_settings():
    shared = {"key": "contact", "profile_key": "phone", "label": "Телефон"}
    local = dict(shared, profile_key=None)
    form = EditedForm(Mock(), {"contact": local}, {"contact": shared})

    assert form.build_field_overrides("contact") == {"profile_key": None}
    assert shared["profile_key"] == "phone"
