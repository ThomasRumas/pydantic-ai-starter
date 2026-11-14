"""Per-file upload size policy enforced at the HTTP trust boundary."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from src.domain.errors import FileTooLargeError
from src.domain.uploads import data_uri_decoded_size


@dataclass(frozen=True, slots=True)
class GuardChatUploads:
    """Reject chat payloads whose base64 data-URI file parts exceed the per-file cap."""

    max_bytes: int

    def execute(self, payload: object) -> None:
        messages = payload.get("messages") if isinstance(payload, dict) else None
        if not isinstance(messages, list):
            return
        for part in _file_parts(messages):
            size = data_uri_decoded_size(part.get("url"))
            if size is None or size <= self.max_bytes:
                continue
            filename = part.get("filename")
            label = filename if isinstance(filename, str) and filename else "unnamed file"
            raise FileTooLargeError(f"{label} exceeds the {self.max_bytes}-byte upload limit")


def _file_parts(messages: Sequence[object]) -> list[dict[str, object]]:
    parts: list[dict[str, object]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        message_parts = message.get("parts")
        if not isinstance(message_parts, list):
            continue
        parts.extend(
            part for part in message_parts if isinstance(part, dict) and part.get("type") == "file"
        )
    return parts
