from __future__ import annotations

import base64

from hypothesis import given
from hypothesis import strategies as st
from src.domain.uploads import data_uri_decoded_size

MEDIA = st.sampled_from(["image/png", "audio/mpeg", "application/octet-stream"])


def data_uri(media_type: str, payload: bytes) -> str:
    return f"data:{media_type};base64,{base64.b64encode(payload).decode()}"


@given(media_type=MEDIA, payload=st.binary(max_size=4096))
def test_a_browser_base64_data_uri_measures_exactly(media_type: str, payload: bytes) -> None:
    assert data_uri_decoded_size(data_uri(media_type, payload)) == len(payload)


@given(media_type=MEDIA, payload=st.binary(max_size=4096))
def test_data_uris_without_base64_or_with_remote_urls_are_not_measurable(
    media_type: str, payload: bytes
) -> None:
    unencoded = f"data:{media_type},plain text"
    assert data_uri_decoded_size(unencoded) is None
    assert data_uri_decoded_size(f"https://provider.example/{media_type}") is None
    assert data_uri_decoded_size("data:,hi") is None


@given(value=st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=40)))
def test_any_untrusted_url_value_measures_or_ignores_without_crashing(value: object) -> None:
    assert data_uri_decoded_size(value) is None or isinstance(data_uri_decoded_size(value), int)


def test_base64_with_inner_padding_garbage_is_not_measurable() -> None:
    assert data_uri_decoded_size("data:image/png;base64,QU=JD") is None
    assert data_uri_decoded_size("data:image/png;base64,Q") is None  # 1 leftover char: invalid b64
