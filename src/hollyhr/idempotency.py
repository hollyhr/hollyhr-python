"""Idempotency key helper for safe HollyHR write requests."""

from __future__ import annotations

import uuid

# 255 max header length minus 1 ("_") minus 36 (UUIDv4) = 218 max prefix length.
MAX_PREFIX_LENGTH = 218


def create_idempotency_key(prefix: str = "idem") -> str:
    """Returns a unique Idempotency-Key value (8-255 printable ASCII chars).

    Reuse the same key only when retrying the exact same write request.
    """
    clean_prefix = prefix.strip() or "idem"
    if len(clean_prefix) > MAX_PREFIX_LENGTH:
        raise ValueError(f"prefix must be at most {MAX_PREFIX_LENGTH} characters")
    if not all(0x21 <= ord(ch) <= 0x7E for ch in clean_prefix):
        raise ValueError("prefix must contain printable ASCII characters without whitespace")
    return f"{clean_prefix}_{uuid.uuid4()}"
