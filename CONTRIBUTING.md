# Contributing

Thanks for helping improve the HollyHR Python SDK.

Before opening a pull request:

1. Open or link an issue that explains the developer problem.
2. Leave `src/hollyhr/_generated` and `openapi/openapi.v1.yaml` as they are:
   HollyHR generates them for each release.
3. In a virtual environment, run `python -m pip install -e ".[dev]"`, then
   `ruff check src/hollyhr examples tests` and `pytest`.
4. Add or update focused tests for behavioural changes.
5. Do not include API keys or employee data.

Small documentation and example fixes are welcome. Public API contract changes
must first ship through HollyHR's versioned API process; this repository does
not independently define new server behaviour.

The HollyHR maintainers review issues and pull requests.
