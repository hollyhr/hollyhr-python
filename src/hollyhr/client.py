"""Thin idiomatic Python client wrapping the generated HollyHR OpenAPI v1 SDK."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

from hollyhr._generated.api.custom_fields_api import CustomFieldsApi
from hollyhr._generated.api.documents_api import DocumentsApi
from hollyhr._generated.api.employers_api import EmployersApi
from hollyhr._generated.api.exports_api import ExportsApi
from hollyhr._generated.api.integrations_api import IntegrationsApi
from hollyhr._generated.api.meta_api import MetaApi
from hollyhr._generated.api.org_units_api import OrgUnitsApi
from hollyhr._generated.api.organisation_api import OrganisationApi
from hollyhr._generated.api.people_api import PeopleApi
from hollyhr._generated.api.provider_mappings_api import ProviderMappingsApi
from hollyhr._generated.api.reference_data_api import ReferenceDataApi
from hollyhr._generated.api.time_off_api import TimeOffApi
from hollyhr._generated.api.webhooks_api import WebhooksApi
from hollyhr._generated.api.working_patterns_api import WorkingPatternsApi
from hollyhr._generated.api_client import ApiClient as GeneratedApiClient
from hollyhr._generated.api_response import ApiResponse
from hollyhr._generated.configuration import Configuration
from hollyhr._generated_meta import HOLLYHR_OPENAPI_VERSION
from hollyhr.errors import HollyHrApiError, ResponseMetadata, extract_response_metadata

DEFAULT_BASE_URL = "https://app.hollyhr.com/api/v1"
SANDBOX_BASE_URL = "https://sandbox.hollyhr.com/api/v1"
DEFAULT_TIMEOUT_SECONDS = 30.0
SDK_VERSION = "1.0.1"

_ISO_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$"
)
_COMPACT_OFFSET_RE = re.compile(r"([+-]\d{2})(\d{2})$")

T = TypeVar("T")


class _PageProtocol(Protocol[T]):
    data: list[T] | None
    pagination: Any


@dataclass(frozen=True, slots=True)
class ConditionalResult(Generic[T]):
    """Result of a conditional GET using ``If-None-Match``."""

    modified: bool
    status: int
    data: T | None
    metadata: ResponseMetadata


def _format_utc_z(value: dt.datetime) -> str:
    """Normalizes a datetime to UTC and formats it with the trailing Z HollyHR requires."""
    utc_dt = value.astimezone(dt.timezone.utc) if value.tzinfo is not None else value
    if utc_dt.microsecond:
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_query_datetime(value: Any) -> Any:
    """Converts OpenAPI Generator's %z timestamp strings (e.g. +0000/+0200) to UTC Z.

    Expands compact ``±HHMM`` offsets to ``±HH:MM`` before ``fromisoformat`` so
    Python 3.10 parses them cleanly as well as Python 3.11+.
    """
    if not isinstance(value, str) or not _ISO_DATETIME_RE.match(value):
        return value
    iso_value = _COMPACT_OFFSET_RE.sub(r"\1:\2", value.replace("Z", "+00:00"))
    try:
        parsed = dt.datetime.fromisoformat(iso_value)
    except ValueError:
        return value
    return _format_utc_z(parsed)


class _HollyHrApiClient(GeneratedApiClient):
    """Generated ApiClient subclass adding UTC Z timestamps, default timeout, and typed errors."""

    def __init__(
        self,
        configuration: Configuration,
        default_timeout: float | tuple[float, float] = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(configuration=configuration)
        self._default_timeout = default_timeout

    def sanitize_for_serialization(self, obj: Any) -> Any:
        if isinstance(obj, dt.datetime):
            return _format_utc_z(obj)
        return super().sanitize_for_serialization(obj)

    def param_serialize(
        self,
        method: Any,
        resource_path: Any,
        path_params: Any = None,
        query_params: Any = None,
        header_params: Any = None,
        body: Any = None,
        post_params: Any = None,
        files: Any = None,
        auth_settings: Any = None,
        collection_formats: Any = None,
        _host: Any = None,
        _request_auth: Any = None,
    ) -> Any:
        normalized_query = query_params
        if query_params:
            normalized_query = [
                (key, _normalize_query_datetime(val)) for key, val in query_params
            ]
        return super().param_serialize(
            method=method,
            resource_path=resource_path,
            path_params=path_params,
            query_params=normalized_query,
            header_params=header_params,
            body=body,
            post_params=post_params,
            files=files,
            auth_settings=auth_settings,
            collection_formats=collection_formats,
            _host=_host,
            _request_auth=_request_auth,
        )

    def call_api(
        self,
        method: Any,
        url: Any,
        header_params: Any = None,
        body: Any = None,
        post_params: Any = None,
        _request_timeout: Any = None,
    ) -> Any:
        timeout = self._default_timeout if _request_timeout is None else _request_timeout
        return super().call_api(
            method=method,
            url=url,
            header_params=header_params,
            body=body,
            post_params=post_params,
            _request_timeout=timeout,
        )

    def response_deserialize(self, response_data: Any, response_types_map: Any = None) -> Any:
        status = int(getattr(response_data, "status", 0) or 0)
        if not 200 <= status <= 299:
            raise HollyHrApiError.from_rest_response(response_data)
        return super().response_deserialize(
            response_data=response_data,
            response_types_map=response_types_map,
        )


def _normalize_base_url(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        raise ValueError("base_url must be a non-empty URL, e.g. https://app.hollyhr.com/api/v1")
    return cleaned


def _extract_next_cursor(page: Any) -> tuple[bool, str | None]:
    pagination = getattr(page, "pagination", None)
    if pagination is None and isinstance(page, dict):
        pagination = page.get("pagination")

    if pagination is not None:
        if isinstance(pagination, dict):
            next_cursor = pagination.get("next_cursor")
            has_more = pagination.get("has_more")
        else:
            next_cursor = getattr(pagination, "next_cursor", None)
            has_more = getattr(pagination, "has_more", None)
    else:
        next_cursor = page.get("next_cursor") if isinstance(page, dict) else getattr(
            page, "next_cursor", None
        )
        has_more = None

    cursor_str = next_cursor if isinstance(next_cursor, str) and next_cursor else None
    more = bool(has_more) if has_more is not None else bool(cursor_str)
    return more, cursor_str


def _extract_page_items(page: Any) -> list[Any]:
    items = page.get("data") if isinstance(page, dict) else getattr(page, "data", None)
    return list(items) if items else []


class HollyHrClient:
    """Official HollyHR REST API v1 client.

    Wraps the OpenAPI-generated services with bearer authentication, bounded
    default timeouts (30s) and explicit retries (disabled by default so callers
    control 429/backoff), UTC ``Z`` timestamp formatting, structured
    ``HollyHrApiError`` exceptions, write-safe ETag and rate-limit metadata
    helpers, conditional ``304 Not Modified`` reads, and cursor pagination.
    """

    def __init__(
        self,
        *,
        token: str,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: str | None = None,
        timeout: float | tuple[float, float] = DEFAULT_TIMEOUT_SECONDS,
        retries: int = 0,
        verify_ssl: bool = True,
        default_headers: dict[str, str] | None = None,
    ) -> None:
        if not token or not token.strip():
            raise ValueError("token must be a non-empty HollyHR API key")
        if isinstance(timeout, tuple):
            if len(timeout) != 2 or timeout[0] <= 0 or timeout[1] <= 0:
                raise ValueError("timeout tuple values must be positive numbers")
        elif timeout <= 0:
            raise ValueError("timeout must be a positive number of seconds")
        if retries < 0:
            raise ValueError("retries must be >= 0")

        config = Configuration(
            host=_normalize_base_url(base_url),
            access_token=token.strip(),
        )
        config.verify_ssl = verify_ssl
        # Disable implicit urllib3 retries (including 429 Retry-After sleeps) by
        # default so callers receive HollyHrApiError immediately and control retries.
        config.retries = retries

        self.api_client = _HollyHrApiClient(
            configuration=config,
            default_timeout=timeout,
        )
        self.api_client.user_agent = (
            user_agent.strip()
            if user_agent and user_agent.strip()
            else f"hollyhr-python/{SDK_VERSION} (openapi/{HOLLYHR_OPENAPI_VERSION})"
        )
        self.api_client.set_default_header("Accept", "application/json")
        if default_headers:
            for header_name, header_value in default_headers.items():
                self.api_client.set_default_header(header_name, header_value)

        self.custom_fields = CustomFieldsApi(self.api_client)
        self.documents = DocumentsApi(self.api_client)
        self.employers = EmployersApi(self.api_client)
        self.exports = ExportsApi(self.api_client)
        self.integrations = IntegrationsApi(self.api_client)
        self.meta = MetaApi(self.api_client)
        self.org_units = OrgUnitsApi(self.api_client)
        self.organisation = OrganisationApi(self.api_client)
        self.people = PeopleApi(self.api_client)
        self.provider_mappings = ProviderMappingsApi(self.api_client)
        self.reference_data = ReferenceDataApi(self.api_client)
        self.time_off = TimeOffApi(self.api_client)
        self.webhooks = WebhooksApi(self.api_client)
        self.working_patterns = WorkingPatternsApi(self.api_client)

    def close(self) -> None:
        """Closes the underlying HTTP connection pool."""
        pool_manager = getattr(self.api_client.rest_client, "pool_manager", None)
        if pool_manager is not None:
            pool_manager.clear()

    def __enter__(self) -> HollyHrClient:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    @staticmethod
    def response_metadata(response: ApiResponse[Any]) -> ResponseMetadata:
        """Extracts request id, write-safe ETag, rate-limit, and replay info from an ApiResponse."""
        return extract_response_metadata(response.headers)

    @staticmethod
    def get_if_modified(call: Callable[[], ApiResponse[T]]) -> ConditionalResult[T]:
        """Runs a ``*_with_http_info`` GET and handles HTTP 304 without raising."""
        try:
            response = call()
        except HollyHrApiError as exc:
            if exc.status == 304:
                return ConditionalResult(
                    modified=False,
                    status=304,
                    data=None,
                    metadata=extract_response_metadata(exc.headers),
                )
            raise

        return ConditionalResult(
            modified=True,
            status=response.status_code,
            data=response.data,
            metadata=extract_response_metadata(response.headers),
        )

    @staticmethod
    def paginate(
        fetch_page: Callable[[str | None], _PageProtocol[T]],
        *,
        cursor: str | None = None,
    ) -> Iterator[T]:
        """Yields items across all cursor-paginated pages of a list endpoint."""
        current_cursor = cursor
        seen_cursors: set[str] = set()
        if current_cursor:
            seen_cursors.add(current_cursor)

        while True:
            page = fetch_page(current_cursor)
            yield from _extract_page_items(page)

            has_more, next_cursor = _extract_next_cursor(page)
            if not has_more or not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            current_cursor = next_cursor
