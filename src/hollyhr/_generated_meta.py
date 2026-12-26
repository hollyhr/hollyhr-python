"""Generated HollyHR OpenAPI contract metadata for the Python SDK.

Regenerate with `pnpm sdk:generate:python` or `pnpm sdk:generate:all`.
Do not edit by hand.
"""

from __future__ import annotations

HOLLYHR_OPENAPI_VERSION: str = "1.0.0"
HOLLYHR_GENERATOR_VERSION: str = "7.28.0"

HOLLYHR_WEBHOOK_EVENT_TYPES: tuple[str, ...] = (
    "person.created",
    "person.updated",
    "person.starting_soon",
    "person.started",
    "person.leaving_soon",
    "person.left",
    "person.ended",
    "person.reactivated",
    "time_off.created",
    "time_off.updated",
    "time_off.approved",
    "time_off.declined",
    "time_off.cancelled",
    "time_off_category.created",
    "time_off_category.updated",
    "time_off_category.archived",
    "time_off_settings.updated",
    "org_unit.created",
    "org_unit.updated",
    "org_unit.archived",
    "org_unit.reactivated",
    "working_pattern.created",
    "working_pattern.updated",
    "working_pattern.archived",
    "webhook.test",
)
