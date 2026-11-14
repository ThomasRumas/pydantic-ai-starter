"""Upload size policy shared by configuration and the application guard."""

from __future__ import annotations

MAX_UPLOAD_BYTES_DEFAULT = 5 * 1024 * 1024


def data_uri_decoded_size(url: object) -> int | None:
    """Exact decoded byte length of a base64 data URI, or None when it is not measurable.

    shortcut: measures browser-emitted base64 data URIs only; remote-URL file parts and
    malformed payloads are left to the SDK adapter's own validation.
    """
    if not isinstance(url, str) or not url.startswith("data:"):
        return None
    header, separator, payload = url.partition(",")
    if not separator or ";base64" not in header:
        return None
    if not payload.isascii():
        return None
    stripped = payload.rstrip("=")
    if "=" in stripped:  # padding is only ever trailing for this character set
        return None
    remainder = len(stripped) % 4
    if remainder == 1:  # no valid base64 encoding has one leftover character
        return None
    return (len(stripped) // 4) * 3 + (remainder - 1 if remainder else 0)


__all__ = ["MAX_UPLOAD_BYTES_DEFAULT", "data_uri_decoded_size"]
