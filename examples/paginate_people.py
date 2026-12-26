#!/usr/bin/env python3
"""Cursor-pagination example for the HollyHR Python SDK."""

from __future__ import annotations

import os
import sys

from hollyhr import DEFAULT_BASE_URL, HollyHrClient


def main() -> None:
    token = os.environ.get("HOLLYHR_API_TOKEN")
    base_url = os.environ.get("HOLLYHR_API_BASE_URL", DEFAULT_BASE_URL)
    if not token:
        raise SystemExit("Set HOLLYHR_API_TOKEN before running this example.")

    with HollyHrClient(
        token=token,
        base_url=base_url,
        user_agent="hollyhr-python-example/paginate-people",
    ) as client:
        count = 0
        for person in client.paginate(
            lambda cursor: client.people.list_people(limit=50, cursor=cursor)
        ):
            count += 1
            print(f"{person.id}\t{person.display_name}\t{person.status_code}")

        print(f"Read {count} people.", file=sys.stderr)


if __name__ == "__main__":
    main()
