# Changelog

The complete public API and SDK changelog is maintained at
[developers.hollyhr.com/changelog](https://developers.hollyhr.com/changelog).
Each `v<version>` tag here holds the source of that version on
[PyPI](https://pypi.org/project/hollyhr/).

## 1.0.1 - 2026-12-23

- With `debug` on, 1.0.0 printed whole requests, including your API key and
  people's details. 1.0.1 logs only the method, path and status. Upgrade, and
  if you turned `debug` on, check who can read that output and replace the key
  if anyone else can.

## 1.0.0 - 2026-12-20

- First release: typed models and operations for REST API v1, cursor
  pagination, typed errors, idempotency keys, conditional reads and updates,
  and webhook signature verification.
