#!/usr/bin/env python3
"""Conditional safe-update example for the HollyHR Python SDK."""

from __future__ import annotations

import json
import os

from hollyhr import DEFAULT_BASE_URL, HollyHrClient, create_idempotency_key, models


def main() -> None:
    token = os.environ.get("HOLLYHR_API_TOKEN")
    base_url = os.environ.get("HOLLYHR_API_BASE_URL", DEFAULT_BASE_URL)
    person_id = os.environ.get("HOLLYHR_PERSON_ID")
    preferred_name = os.environ.get("HOLLYHR_PREFERRED_NAME", "Addie")

    if not token or not person_id:
        raise SystemExit("Set HOLLYHR_API_TOKEN and HOLLYHR_PERSON_ID before running this example.")

    with HollyHrClient(
        token=token,
        base_url=base_url,
        user_agent="hollyhr-python-example/safe-update-person",
    ) as client:
        current = client.people.get_person_with_http_info(person_id)
        current_meta = client.response_metadata(current)
        if not current_meta.etag:
            raise SystemExit(
                "The person read did not return a write-safe ETag, so nothing was changed."
            )

        updated = client.people.update_person_with_http_info(
            person_id=person_id,
            idempotency_key=create_idempotency_key("update_person"),
            if_match=current_meta.etag,
            update_person_request=models.UpdatePersonRequest(preferred_name=preferred_name),
        )
        updated_meta = client.response_metadata(updated)
        print(
            json.dumps(
                {
                    "request_id": updated_meta.request_id,
                    "etag": updated_meta.etag,
                    "replayed": updated_meta.replayed,
                    "person": updated.data.data.to_dict(),
                },
                indent=2,
                default=str,
            )
        )


if __name__ == "__main__":
    main()
