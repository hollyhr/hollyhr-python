"""Typed error, rate-limit, and response-metadata models for the HollyHR Python SDK."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from hollyhr._generated.exceptions import ApiException


@dataclass(frozen=True, slots=True)
class RateLimit:
    """Rate-limit headers returned by the HollyHR REST API."""

    limit: str | None = None
    remaining: str | None = None
    reset: str | None = None
    retry_after: str | None = None


@dataclass(frozen=True, slots=True)
class ResponseMetadata:
    """Write-safe ETag, request id, rate-limit, and idempotency-replay metadata."""

    request_id: str | None = None
    etag: str | None = None
    rate_limit: RateLimit | None = None
    replayed: bool = False


def _header_value(headers: Mapping[str, str] | None, name: str) -> str | None:
    if not headers:
        return None
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target and value is not None:
            text = str(value).strip()
            if text:
                return text
    return None


def extract_rate_limit(headers: Mapping[str, str] | None) -> RateLimit | None:
    """Extracts HollyHR rate-limit headers, returning None when none are present."""
    limit = _header_value(headers, "ratelimit-limit")
    remaining = _header_value(headers, "ratelimit-remaining")
    reset = _header_value(headers, "ratelimit-reset")
    retry_after = _header_value(headers, "retry-after")
    if not any((limit, remaining, reset, retry_after)):
        return None
    return RateLimit(
        limit=limit,
        remaining=remaining,
        reset=reset,
        retry_after=retry_after,
    )


def extract_write_etag(headers: Mapping[str, str] | None) -> str | None:
    """Extracts the write-safe resource validator from response headers.

    Prefers ``HollyHR-Resource-ETag``, falls back to a strong ``ETag``, and
    never exposes a weak ``W/`` cache-only ETag as write-safe.
    """
    provider_resistant = _header_value(headers, "hollyhr-resource-etag")
    if provider_resistant and not provider_resistant.startswith("W/"):
        return provider_resistant

    standard = _header_value(headers, "etag")
    if standard and not standard.startswith("W/"):
        return standard

    return None


def extract_response_metadata(
    headers: Mapping[str, str] | None,
) -> ResponseMetadata:
    """Extracts request id, write-safe ETag, rate limit, and replay flag from HTTP headers."""
    request_id = _header_value(headers, "x-request-id") or _header_value(
        headers, "x-correlation-id"
    )
    replayed_header = _header_value(headers, "idempotency-replayed")
    replayed = bool(replayed_header and replayed_header.lower() == "true")
    return ResponseMetadata(
        request_id=request_id,
        etag=extract_write_etag(headers),
        rate_limit=extract_rate_limit(headers),
        replayed=replayed,
    )


def _parse_error_envelope(raw_body: str | None) -> dict[str, Any] | None:
    if not raw_body:
        return None
    try:
        parsed = json.loads(raw_body)
    except ValueError:
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
        return parsed["error"]
    return None


class HollyHrApiError(ApiException):
    """Structured exception raised when the HollyHR API returns a non-2xx response."""

    def __init__(
        self,
        *,
        status: int,
        message: str,
        code: str | None = None,
        reason: str | None = None,
        request_id: str | None = None,
        required_scope: str | None = None,
        details: list[dict[str, Any]] | None = None,
        rate_limit: RateLimit | None = None,
        headers: Mapping[str, str] | None = None,
        raw_body: str | None = None,
        http_reason: str | None = None,
    ) -> None:
        super().__init__(status=status, reason=http_reason, body=raw_body)
        self.status: int = status
        self.message: str = message
        self.code: str | None = code
        self.reason: str | None = reason
        self.http_reason: str | None = http_reason
        self.request_id: str | None = request_id
        self.required_scope: str | None = required_scope
        self.details: list[dict[str, Any]] | None = details
        self.rate_limit: RateLimit | None = rate_limit
        self.headers: dict[str, str] = {str(k): str(v) for k, v in (headers or {}).items()}
        self.raw_body: str | None = raw_body

    @classmethod
    def from_rest_response(cls, response_data: Any) -> HollyHrApiError:
        """Builds a HollyHrApiError directly from a generated RESTResponse object."""
        status = int(getattr(response_data, "status", 0) or 0)
        http_reason = getattr(response_data, "reason", None)
        headers = getattr(response_data, "headers", None) or {}
        raw_bytes = getattr(response_data, "data", None)
        raw_body: str | None
        if isinstance(raw_bytes, bytes):
            raw_body = raw_bytes.decode("utf-8", errors="replace")
        elif isinstance(raw_bytes, str):
            raw_body = raw_bytes
        else:
            raw_body = None

        envelope = _parse_error_envelope(raw_body)
        metadata = extract_response_metadata(headers)

        code = envelope.get("code") if envelope and isinstance(envelope.get("code"), str) else None
        reason = (
            envelope.get("reason") if envelope and isinstance(envelope.get("reason"), str) else None
        )
        envelope_message = (
            envelope.get("message")
            if envelope and isinstance(envelope.get("message"), str)
            else None
        )
        request_id = (
            envelope.get("request_id")
            if envelope and isinstance(envelope.get("request_id"), str)
            else metadata.request_id
        )
        required_scope = (
            envelope.get("required_scope")
            if envelope and isinstance(envelope.get("required_scope"), str)
            else None
        )
        raw_details = envelope.get("details") if envelope else None
        details = raw_details if isinstance(raw_details, list) else None

        message = envelope_message or f"HollyHR API returned {status}"
        return cls(
            status=status,
            message=message,
            code=code,
            reason=reason,
            request_id=request_id,
            required_scope=required_scope,
            details=details,
            rate_limit=metadata.rate_limit,
            headers=headers,
            raw_body=raw_body,
            http_reason=http_reason,
        )

    def __str__(self) -> str:
        parts = [f"HTTP {self.status}"]
        if self.code:
            parts.append(self.code)
        if self.reason:
            parts.append(f"({self.reason})")
        summary = " ".join(parts)
        suffix = f" [request_id={self.request_id}]" if self.request_id else ""
        return f"{summary}: {self.message}{suffix}"
