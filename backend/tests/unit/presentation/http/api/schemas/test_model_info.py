from __future__ import annotations

import json
from dataclasses import fields

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from src.application.model_info import ModelInfoResult
from src.presentation.http.api.schemas.model_info import ModelInfoResponse


@given(name=st.text(min_size=1, max_size=32), context_size=st.integers(min_value=1))
def test_from_domain_carries_every_model_info_field(name: str, context_size: int) -> None:
    result = ModelInfoResult(name, context_size)
    response = ModelInfoResponse.from_domain(result)
    assert response.name == result.name
    assert response.context_size == result.context_size
    assert json.loads(response.model_dump_json()) == {"name": name, "context_size": context_size}


def test_boundary_fields_match_domain_fields() -> None:
    assert [field.name for field in fields(ModelInfoResult)] == list(ModelInfoResponse.model_fields)


def test_wire_keys_are_name_and_context_size() -> None:
    payload = ModelInfoResponse.from_domain(ModelInfoResult("detected-model", 131072))
    assert payload.model_dump(mode="json") == {"name": "detected-model", "context_size": 131072}


def test_empty_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse(name="", context_size=1)


def test_non_positive_context_size_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse(name="model", context_size=0)


def test_wire_payload_missing_context_size_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelInfoResponse.model_validate({"name": "model"})
    with pytest.raises(ValidationError):
        ModelInfoResponse.model_validate({"name": "model", "ctx": 10})
