from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from src.domain.model_info import ModelMetadata
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.presentation.http.api.schemas.model_info import ModelInfoResponse, ModelsInfoResponse

MODALITIES = st.lists(st.text(min_size=1, max_size=8), min_size=1, max_size=3)
ENTRY_FIELDS = {"id", "context_size", "input_modalities", "output_modalities"}
ACTIVE_MODEL = "configured-model"


@given(
    name=st.text(min_size=1, max_size=32),
    context_window=st.one_of(st.none(), st.integers(min_value=1, max_value=10_000_000)),
    inputs=MODALITIES,
    outputs=MODALITIES,
)
def test_from_domain_carries_every_model_field(
    name: str,
    context_window: int | None,
    inputs: list[str],
    outputs: list[str],
) -> None:
    model = ModelMetadata(name, context_window, tuple(inputs), tuple(outputs))

    payload = ModelsInfoResponse.from_domain([model], ACTIVE_MODEL, MAX_UPLOAD_BYTES_DEFAULT)

    assert json.loads(payload.model_dump_json()) == {
        "models": [
            {
                "id": name,
                "context_size": context_window,
                "input_modalities": inputs,
                "output_modalities": outputs,
            }
        ],
        "active_model": ACTIVE_MODEL,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_from_domain_keeps_provider_order_and_empty_list() -> None:
    payload = ModelsInfoResponse.from_domain(
        [ModelMetadata("first"), ModelMetadata("second")], ACTIVE_MODEL, MAX_UPLOAD_BYTES_DEFAULT
    )
    assert [entry.id for entry in payload.models] == ["first", "second"]
    assert [entry.context_size for entry in payload.models] == [None, None]
    assert ModelsInfoResponse.from_domain([], ACTIVE_MODEL, MAX_UPLOAD_BYTES_DEFAULT).model_dump(
        mode="json"
    ) == {
        "models": [],
        "active_model": ACTIVE_MODEL,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_from_domain_names_a_default_the_provider_never_listed() -> None:
    payload = ModelsInfoResponse.from_domain(
        [ModelMetadata("other")], "configured-default", MAX_UPLOAD_BYTES_DEFAULT
    )
    assert payload.active_model == "configured-default"
    assert [entry.id for entry in payload.models] == ["other"]


def test_boundary_model_fields_are_the_wire_keys() -> None:
    assert list(ModelsInfoResponse.model_fields) == ["models", "active_model", "max_upload_bytes"]
    assert set(ModelInfoResponse.model_fields) == ENTRY_FIELDS


def test_absent_context_size_is_serialised_as_null() -> None:
    payload = ModelsInfoResponse.from_domain(
        [ModelMetadata("agentic")], ACTIVE_MODEL, MAX_UPLOAD_BYTES_DEFAULT
    )
    assert payload.model_dump(mode="json") == {
        "models": [
            {
                "id": "agentic",
                "context_size": None,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
            }
        ],
        "active_model": ACTIVE_MODEL,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_empty_id_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse(
            id="", context_size=1, input_modalities=["text"], output_modalities=["text"]
        )


def test_empty_active_model_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelsInfoResponse.model_validate({"models": [], "active_model": ""})


def test_non_positive_context_size_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse(
            id="model", context_size=0, input_modalities=["text"], output_modalities=["text"]
        )


def test_wire_payload_missing_any_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse.model_validate({"id": "model"})
    with pytest.raises(ValidationError):
        ModelInfoResponse.model_validate({"id": "model", "ctx": 10})
    with pytest.raises(ValidationError):
        ModelsInfoResponse.model_validate({})
    with pytest.raises(ValidationError):
        ModelsInfoResponse.model_validate({"models": []})
    with pytest.raises(ValidationError):
        ModelsInfoResponse.model_validate(
            {"models": [], "active_model": ACTIVE_MODEL, "max_upload_bytes": 0}
        )
    with pytest.raises(ValidationError):
        ModelsInfoResponse.model_validate({"models": [], "active_model": ACTIVE_MODEL})


def test_unknown_provider_keys_never_reach_the_wire() -> None:
    payload = ModelInfoResponse.model_validate(
        {
            "id": "agentic",
            "context_size": 32768,
            "aliases": ["agentic-alias"],
            "sidecars": ["a"],
            "input_modalities": ["text"],
            "output_modalities": ["text"],
        }
    )
    assert payload.model_dump(mode="json") == {
        "id": "agentic",
        "context_size": 32768,
        "input_modalities": ["text"],
        "output_modalities": ["text"],
    }
