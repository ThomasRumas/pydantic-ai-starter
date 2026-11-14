from __future__ import annotations

import base64
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.application.uploads import GuardChatUploads
from src.domain.errors import FileTooLargeError

CAPS = st.integers(min_value=1, max_value=2048)
FILENAMES = st.one_of(st.none(), st.just(""), st.text(min_size=1, max_size=12))


def _file_part(payload: bytes, filename: object) -> dict[str, object]:
    part: dict[str, object] = {
        "type": "file",
        "url": f"data:audio/mpeg;base64,{base64.b64encode(payload).decode()}",
        "mediaType": "audio/mpeg",
    }
    if filename is not None:
        part["filename"] = filename
    return part


def _payload(*parts: dict[str, object]) -> dict[str, object]:
    return {"messages": [{"role": "user", "id": "m", "parts": list(parts)}]}


@given(payload_bytes=st.binary(max_size=1024), max_bytes=CAPS, filename=FILENAMES)
def test_the_guard_rejects_exactly_the_parts_whose_decoded_bytes_exceed_the_cap(
    payload_bytes: bytes, max_bytes: int, filename: object
) -> None:
    part = _file_part(payload_bytes, filename)

    if len(payload_bytes) <= max_bytes:
        GuardChatUploads(max_bytes).execute(_payload(part))
    else:
        with pytest.raises(FileTooLargeError) as caught:
            GuardChatUploads(max_bytes).execute(_payload(part))
        label = filename if isinstance(filename, str) and filename else "unnamed file"
        assert label in str(caught.value)
        assert str(max_bytes) in str(caught.value)


@given(oversized=st.binary(min_size=8, max_size=512), kept=st.binary(max_size=8))
def test_each_file_part_is_capped_individually_and_one_offender_rejects_the_request(
    oversized: bytes, kept: bytes
) -> None:
    max_bytes = len(oversized)  # the offending part is exactly one byte over; `kept` is never over
    parts: list[dict[str, object]] = [
        _file_part(kept, "small.bin"),
        {"type": "text", "text": "look"},
        _file_part(oversized + b"x", "large.bin"),
    ]
    with pytest.raises(FileTooLargeError, match=r"large\.bin"):
        GuardChatUploads(max_bytes).execute(_payload(*parts))


@given(
    body=st.one_of(
        st.none(),
        st.booleans(),
        st.lists(st.none(), max_size=3),
        st.dictionaries(st.text(max_size=4), st.none(), max_size=3),
        st.builds(
            lambda messages: {"messages": messages},
            st.lists(
                st.one_of(
                    st.none(),
                    st.text(max_size=4),
                    st.dictionaries(st.text(max_size=4), st.none(), max_size=2),
                    st.builds(
                        lambda parts: {"role": "user", "parts": parts},
                        st.lists(
                            st.one_of(
                                st.none(),
                                st.text(max_size=4),
                                st.fixed_dictionaries(
                                    {"type": st.just("file"), "url": st.text(max_size=40)}
                                ),
                            ),
                            max_size=3,
                        ),
                    ),
                ),
                max_size=3,
            ),
        ),
    )
)
def test_the_guard_never_crashes_on_payloads_the_sdk_adapter_still_owns(body: object) -> None:
    GuardChatUploads(16).execute(json.loads(json.dumps(body)))


@given(payload_bytes=st.binary(max_size=512), max_bytes=CAPS)
def test_remote_url_file_parts_are_left_to_the_sdk_adapter(
    payload_bytes: bytes, max_bytes: int
) -> None:
    part: dict[str, object] = {
        "type": "file",
        "url": "https://provider.example/file.mp3",
        "mediaType": "audio/mpeg",
    }
    GuardChatUploads(max_bytes).execute(_payload(part))
