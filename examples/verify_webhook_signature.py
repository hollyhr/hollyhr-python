#!/usr/bin/env python3
"""Webhook signature verification example for the HollyHR Python SDK."""

from __future__ import annotations

import os
from pathlib import Path

from hollyhr import verify_webhook_signature


def main() -> None:
    secret = os.environ.get("HOLLYHR_WEBHOOK_SECRET")
    payload_path = os.environ.get("HOLLYHR_WEBHOOK_PAYLOAD_PATH")
    signature_header = os.environ.get("HOLLYHR_WEBHOOK_SIGNATURE")
    timestamp_header = os.environ.get("HOLLYHR_WEBHOOK_TIMESTAMP")

    if not secret or not payload_path or not signature_header or not timestamp_header:
        raise SystemExit(
            "Set HOLLYHR_WEBHOOK_SECRET, HOLLYHR_WEBHOOK_PAYLOAD_PATH, "
            "HOLLYHR_WEBHOOK_SIGNATURE, and HOLLYHR_WEBHOOK_TIMESTAMP."
        )

    raw_payload = Path(payload_path).read_bytes()
    valid = verify_webhook_signature(
        payload=raw_payload,
        secret=secret,
        signature_header=signature_header,
        timestamp_header=timestamp_header,
    )
    if not valid:
        raise SystemExit("Webhook signature is invalid or outside replay tolerance.")

    print("Webhook signature is valid.")


if __name__ == "__main__":
    main()
