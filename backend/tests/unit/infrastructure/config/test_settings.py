from __future__ import annotations

import json
import os

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from pydantic_settings import SettingsError
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS, Settings, get_settings
from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH

# Bounded alphabet: generated values must be representable in os.environ (no surrogates, no NUL).
ENV_CHARS = st.characters(min_codepoint=0x20, max_codepoint=0x2FFF)
ENV_TEXT = st.text(alphabet=ENV_CHARS, max_size=200)


@given(raw=ENV_TEXT)
def test_any_cors_env_value_yields_only_string_origins(raw: str) -> None:
    get_settings.cache_clear()
    os.environ["CORS_ORIGINS"] = raw
    try:
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
            assert get_settings().cors_origins == parsed
        else:
            with pytest.raises((SettingsError, ValidationError)):
                get_settings()
    finally:
        os.environ.pop("CORS_ORIGINS", None)
        get_settings.cache_clear()


@given(items=st.lists(st.text(max_size=50)))
def test_valid_string_list_passes_through_verbatim(items: list[str]) -> None:
    assert Settings(cors_origins=items).cors_origins == items


# `null` is a hypothesis counterexample the generator rarely redraws, so pin it deterministically.
@pytest.mark.parametrize(
    "raw", ["null", "true", "123", '"http://x.example"', '{"a": 1}', "garbage"]
)
def test_non_list_json_values_are_rejected(raw: str, monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", raw)
    get_settings.cache_clear()
    try:
        with pytest.raises((SettingsError, ValidationError)):
            get_settings()
    finally:
        get_settings.cache_clear()


@given(items=st.lists(st.one_of(st.none(), st.booleans(), st.integers()), min_size=1))
def test_non_string_items_never_reach_cors_origins(items: list[bool | int | None]) -> None:
    os.environ["CORS_ORIGINS"] = json.dumps(items)
    try:
        get_settings.cache_clear()
        with pytest.raises((SettingsError, ValidationError)):
            get_settings()
    finally:
        os.environ.pop("CORS_ORIGINS", None)
        get_settings.cache_clear()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('["https://a.example"]', ["https://a.example"]),
        ('json:["https://b.example"]', ["https://b.example"]),
    ],
)
def test_json_array_is_accepted_in_both_supported_forms(
    raw: str, expected: list[str], monkeypatch
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", raw)
    get_settings.cache_clear()
    try:
        assert get_settings().cors_origins == expected
    finally:
        get_settings.cache_clear()


def test_defaults_apply_when_env_unset(monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("CONFIG_PATH", raising=False)
    monkeypatch.delenv("MAX_UPLOAD_BYTES", raising=False)
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.cors_origins == DEFAULT_CORS_ORIGINS
        assert settings.config_path == DEFAULT_CONFIG_PATH
        assert settings.max_upload_bytes == MAX_UPLOAD_BYTES_DEFAULT
    finally:
        get_settings.cache_clear()


@given(cap=st.integers(min_value=1, max_value=10**12))
def test_valid_max_upload_bytes_env_value_passes_through(cap: int) -> None:
    get_settings.cache_clear()
    os.environ["MAX_UPLOAD_BYTES"] = str(cap)
    try:
        assert get_settings().max_upload_bytes == cap
    finally:
        os.environ.pop("MAX_UPLOAD_BYTES", None)
        get_settings.cache_clear()


@pytest.mark.parametrize("raw", ["0", "-1", "5.5", "many", "", "null", "false"])
def test_invalid_max_upload_bytes_env_values_are_rejected(raw: str, monkeypatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_BYTES", raw)
    get_settings.cache_clear()
    try:
        with pytest.raises((SettingsError, ValidationError)):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_configured_json_array_is_used(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["https://frontend.example"]')
    get_settings.cache_clear()
    try:
        assert get_settings().cors_origins == ["https://frontend.example"]
    finally:
        get_settings.cache_clear()


def test_settings_are_resolved_once() -> None:
    assert get_settings() is get_settings()


def test_cache_clear_rereads_environment(monkeypatch) -> None:
    cached = get_settings()
    monkeypatch.setenv("CORS_ORIGINS", '["https://another.example"]')
    try:
        get_settings.cache_clear()
        assert get_settings().cors_origins == ["https://another.example"]
        assert cached.cors_origins == DEFAULT_CORS_ORIGINS
    finally:
        get_settings.cache_clear()


def test_the_travel_server_defaults_match_compose_and_can_be_overridden(monkeypatch) -> None:
    defaults = Settings()
    assert defaults.trvl_url == "http://127.0.0.1:10001/mcp"
    assert defaults.trvl_token.get_secret_value() == "local-dev-token"
    monkeypatch.setenv("TRVL_URL", "http://trvl:8080/mcp")
    monkeypatch.setenv("TRVL_TOKEN", "secret")
    overridden = Settings()
    assert overridden.trvl_url == "http://trvl:8080/mcp"
    assert overridden.trvl_token.get_secret_value() == "secret"
    assert "secret" not in repr(overridden)
