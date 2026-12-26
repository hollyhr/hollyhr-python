"""Official Python SDK for the HollyHR public REST API v1."""

from __future__ import annotations

from hollyhr._generated import models
from hollyhr._generated_meta import (
    HOLLYHR_GENERATOR_VERSION,
    HOLLYHR_OPENAPI_VERSION,
    HOLLYHR_WEBHOOK_EVENT_TYPES,
)
from hollyhr.client import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT_SECONDS,
    SANDBOX_BASE_URL,
    SDK_VERSION,
    ConditionalResult,
    HollyHrClient,
)
from hollyhr.errors import (
    HollyHrApiError,
    RateLimit,
    ResponseMetadata,
    extract_rate_limit,
    extract_response_metadata,
    extract_write_etag,
)
from hollyhr.idempotency import create_idempotency_key
from hollyhr.webhooks import verify_webhook_signature

__version__ = SDK_VERSION

__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT_SECONDS",
    "HOLLYHR_GENERATOR_VERSION",
    "HOLLYHR_OPENAPI_VERSION",
    "HOLLYHR_WEBHOOK_EVENT_TYPES",
    "SANDBOX_BASE_URL",
    "SDK_VERSION",
    "ConditionalResult",
    "HollyHrApiError",
    "HollyHrClient",
    "RateLimit",
    "ResponseMetadata",
    "__version__",
    "create_idempotency_key",
    "extract_rate_limit",
    "extract_response_metadata",
    "extract_write_etag",
    "models",
    "verify_webhook_signature",
]
