#!/usr/bin/env python3
"""Minimal first-call example for the HollyHR Python SDK."""

from __future__ import annotations

import dataclasses
import json
import os
import sys

from hollyhr import DEFAULT_BASE_URL, HollyHrApiError, HollyHrClient


def main() -> None:
    token = os.environ.get("HOLLYHR_API_TOKEN")
    base_url = os.environ.get("HOLLYHR_API_BASE_URL", DEFAULT_BASE_URL)
    if not token:
        raise SystemExit("Set HOLLYHR_API_TOKEN before running this example.")

    with HollyHrClient(
        token=token,
        base_url=base_url,
        user_agent="hollyhr-python-example/first-call",
    ) as client:
        try:
            response = client.people.list_people_with_http_info(limit=10)
        except HollyHrApiError as exc:
            print(
                json.dumps(
                    {
                        "status": exc.status,
                        "code": exc.code,
                        "reason": exc.reason,
                        "required_scope": exc.required_scope,
                        "request_id": exc.request_id,
                        "message": exc.message,
                    },
                    indent=2,
                ),
                file=sys.stderr,
            )
            raise SystemExit(1) from exc

        meta = client.response_metadata(response)
        print(
            json.dumps(
                {
                    "request_id": meta.request_id,
                    "rate_limit": dataclasses.asdict(meta.rate_limit) if meta.rate_limit else None,
                    "people_count": len(response.data.data),
                    "people": [person.to_dict() for person in response.data.data],
                },
                indent=2,
                default=str,
            )
        )


if __name__ == "__main__":
    main()
