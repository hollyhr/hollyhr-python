"""HMAC-SHA256 webhook signature verification for HollyHR v1 webhook deliveries."""

from __future__ import annotations

import hashlib
import hmac
import time

_MAX_TIMESTAMP_DIGITS = 20
_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


def _signature_values(header: str) -> list[str]:
    """Extracts every valid 64-char ASCII hex ``v1=`` signature from a comma-separated header."""
    values: list[str] = []
    for part in header.split(","):
        cleaned = part.strip()
        if cleaned.startswith("v1="):
            digest = cleaned[3:]
            if len(digest) == 64 and all(ch in _HEX_CHARS for ch in digest):
                values.append(digest.lower())
    return values


def verify_webhook_signature(
    *,
    payload: str | bytes,
    secret: str,
    signature_header: str,
    timestamp_header: str,
    tolerance_seconds: int = 300,
    now: float | None = None,
) -> bool:
    """Verifies a HollyHR ``HollyHR-Webhook-Signature`` delivery header.

    HollyHR signs ``<HollyHR-Webhook-Timestamp>.<raw body>`` using HMAC-SHA256
    with the endpoint's signing secret, where the timestamp is Unix seconds.
    During secret rotation, ``HollyHR-Webhook-Signature`` contains two
    comma-separated ``v1=<hex>`` entries; matching either succeeds.

    Deliveries outside ``tolerance_seconds`` (default 300 seconds / 5 minutes)
    are refused. Malformed headers return ``False`` without raising. Pass the
    raw HTTP body bytes or text before any JSON parsing.
    """
    if not secret or tolerance_seconds < 0:
        return False

    if not isinstance(signature_header, str) or not isinstance(timestamp_header, str):
        return False

    signatures = _signature_values(signature_header)
    if not signatures:
        return False

    if (
        not timestamp_header
        or len(timestamp_header) > _MAX_TIMESTAMP_DIGITS
        or not timestamp_header.isascii()
        or not timestamp_header.isdigit()
    ):
        return False

    current_time = time.time() if now is None else now
    if abs(current_time - int(timestamp_header)) > tolerance_seconds:
        return False

    raw_payload = payload.encode("utf-8") if isinstance(payload, str) else payload
    signed_payload = f"{timestamp_header}.".encode("ascii") + raw_payload
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest().encode("ascii")

    return any(hmac.compare_digest(expected, candidate.encode("ascii")) for candidate in signatures)
