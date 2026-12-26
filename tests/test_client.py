"""Unit tests for the HollyHR Python SDK wrapper, errors, paging, and webhooks."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
import urllib3

from hollyhr import (
    DEFAULT_TIMEOUT_SECONDS,
    HOLLYHR_OPENAPI_VERSION,
    HOLLYHR_WEBHOOK_EVENT_TYPES,
    HollyHrApiError,
    HollyHrClient,
    create_idempotency_key,
    models,
    verify_webhook_signature,
)


def _start_server(handler_cls: type[BaseHTTPRequestHandler]) -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}/api/v1"


def _sample_person(
    person_id: str = "per_7k3m9q2vx6rt", preferred_name: str | None = None
) -> dict[str, Any]:
    return {
        "id": person_id,
        "work_email": "maya@example.com",
        "first_name": "Maya",
        "preferred_name": preferred_name,
        "last_name": "Patel",
        "display_name": "Maya Patel",
        "staff_id": "EMP-001",
        "job_title": "Designer",
        "department": {"id": "unit_ab6q2t5wy9rx", "name": "Product"},
        "manager": None,
        "work_place": None,
        "work_type": None,
        "working_pattern": None,
        "daily_working_minutes": None,
        "contracted_weekly_minutes": 2250,
        "full_time_weekly_minutes": 2250,
        "fte": 1.0,
        "part_year": False,
        "hours_mostly_variable": False,
        "irregular_hours": False,
        "status": "Active",
        "status_code": "active",
        "start_date": "2026-01-05",
        "start_date_unconfirmed": False,
        "end_date": None,
        "created_at": "2026-01-05T09:00:00Z",
        "updated_at": "2026-01-05T09:00:00Z",
        "future_additive_field": "kept_in_additional_properties",
    }


def test_auth_headers_write_etag_and_replayed_metadata() -> None:
    recorded: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_PATCH(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            recorded.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "idempotency_key": self.headers.get("Idempotency-Key"),
                    "if_match": self.headers.get("If-Match"),
                    "user_agent": self.headers.get("User-Agent"),
                    "body": body,
                }
            )
            payload = json.dumps({"data": _sample_person(preferred_name="Addie")}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("ETag", 'W/"weak-cache-etag"')
            self.send_header("HollyHR-Resource-ETag", '"strong-write-etag"')
            self.send_header("X-Request-Id", "req_py_123")
            self.send_header("RateLimit-Limit", "120")
            self.send_header("RateLimit-Remaining", "119")
            self.send_header("RateLimit-Reset", "60")
            self.send_header("Idempotency-Replayed", "true")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(
            token="hhr_test_123",
            base_url=base_url,
            user_agent="hollyhr-python-test/1.0",
        ) as client:
            response = client.people.update_person_with_http_info(
                person_id="per_7k3m9q2vx6rt",
                idempotency_key="fake-idempotency-key-1",
                if_match='"prev-etag"',
                update_person_request=models.UpdatePersonRequest(preferred_name="Addie"),
            )
            meta = client.response_metadata(response)
            assert response.data.data.id == "per_7k3m9q2vx6rt"
            assert response.data.data.preferred_name == "Addie"
            assert (
                response.data.data.additional_properties["future_additive_field"]
                == "kept_in_additional_properties"
            )
            assert meta.etag == '"strong-write-etag"'
            assert meta.request_id == "req_py_123"
            assert meta.replayed is True
            assert meta.rate_limit is not None
            assert meta.rate_limit.limit == "120"
            assert meta.rate_limit.remaining == "119"
            assert meta.rate_limit.reset == "60"

        assert recorded[0]["path"] == "/api/v1/people/per_7k3m9q2vx6rt"
        assert recorded[0]["auth"] == "Bearer hhr_test_123"
        assert recorded[0]["idempotency_key"] == "fake-idempotency-key-1"
        assert recorded[0]["if_match"] == '"prev-etag"'
        assert recorded[0]["user_agent"] == "hollyhr-python-test/1.0"
        assert recorded[0]["body"] == {"preferred_name": "Addie"}
    finally:
        server.shutdown()


def test_weak_etag_is_never_exposed_as_write_safe() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            payload = json.dumps({"data": _sample_person()}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("ETag", 'W/"weak-only"')
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            response = client.people.get_person_with_http_info("per_7k3m9q2vx6rt")
            meta = client.response_metadata(response)
            assert meta.etag is None
    finally:
        server.shutdown()


def test_raises_typed_api_error_with_envelope_metadata() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            payload = json.dumps(
                {
                    "error": {
                        "code": "permission_denied",
                        "reason": "scope_missing",
                        "message": "This API key lacks the people:read scope.",
                        "required_scope": "people:read",
                        "request_id": "req_denied_py",
                    }
                }
            ).encode("utf-8")
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "30")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            with pytest.raises(HollyHrApiError) as exc_info:
                client.people.list_people(limit=10)
            err = exc_info.value
            assert err.status == 403
            assert err.code == "permission_denied"
            assert err.reason == "scope_missing"
            assert err.required_scope == "people:read"
            assert err.request_id == "req_denied_py"
            assert err.rate_limit is not None
            assert err.rate_limit.retry_after == "30"
    finally:
        server.shutdown()


def test_get_if_modified_handles_304_without_raising() -> None:
    calls = 0

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            nonlocal calls
            calls += 1
            if self.headers.get("If-None-Match") == '"etag-1"':
                self.send_response(304)
                self.send_header("HollyHR-Resource-ETag", '"etag-1"')
                self.send_header("X-Request-Id", "req_304")
                self.end_headers()
                return
            payload = json.dumps({"data": _sample_person()}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("HollyHR-Resource-ETag", '"etag-2"')
            self.send_header("X-Request-Id", "req_200")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            not_modified = client.get_if_modified(
                lambda: client.people.get_person_with_http_info(
                    "per_7k3m9q2vx6rt", if_none_match='"etag-1"'
                )
            )
            assert not_modified.modified is False
            assert not_modified.status == 304
            assert not_modified.data is None
            assert not_modified.metadata.etag == '"etag-1"'
            assert not_modified.metadata.request_id == "req_304"

            fresh = client.get_if_modified(
                lambda: client.people.get_person_with_http_info(
                    "per_7k3m9q2vx6rt", if_none_match='"etag-0"'
                )
            )
            assert fresh.modified is True
            assert fresh.status == 200
            assert fresh.data is not None
            assert fresh.data.data.id == "per_7k3m9q2vx6rt"
            assert fresh.metadata.etag == '"etag-2"'
            assert calls == 2
    finally:
        server.shutdown()


def test_paginate_walks_cursor_pages() -> None:
    seen_paths: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            seen_paths.append(self.path)
            if "cursor=cur_2" in self.path:
                body = {
                    "data": [_sample_person("per_8m4n0r3wy7sv")],
                    "pagination": {"has_more": False, "next_cursor": None, "limit": 1},
                }
            else:
                body = {
                    "data": [_sample_person("per_7k3m9q2vx6rt")],
                    "pagination": {"has_more": True, "next_cursor": "cur_2", "limit": 1},
                }
            payload = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            ids = [
                person.id
                for person in client.paginate(
                    lambda cursor: client.people.list_people(limit=1, cursor=cursor)
                )
            ]
        assert ids == ["per_7k3m9q2vx6rt", "per_8m4n0r3wy7sv"]
        assert len(seen_paths) == 2
        assert "cursor=cur_2" in seen_paths[1]
    finally:
        server.shutdown()


def test_generated_metadata_and_idempotency_key() -> None:
    assert HOLLYHR_OPENAPI_VERSION == "1.0.0"
    assert "person.updated" in HOLLYHR_WEBHOOK_EVENT_TYPES
    assert "time_off.approved" in HOLLYHR_WEBHOOK_EVENT_TYPES

    key = create_idempotency_key("create_person")
    assert key.startswith("create_person_")
    assert 8 <= len(key) <= 255
    assert key != create_idempotency_key("create_person")


def test_verify_webhook_signature_supports_rotation_and_replay_window() -> None:
    payload = b'{"id":"evt_1","type":"person.updated"}'
    now = 1781766000.0
    timestamp = str(int(now))
    secret = "whsec_current"
    sig = hmac.new(
        secret.encode("utf-8"),
        f"{timestamp}.".encode("ascii") + payload,
        hashlib.sha256,
    ).hexdigest()

    # Valid with rotated comma-separated dual signature header (str or bytes payload)
    assert verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={'0' * 64}, v1={sig}",
        timestamp_header=timestamp,
        now=now + 120,
    )
    assert verify_webhook_signature(
        payload=payload.decode("utf-8"),
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header=timestamp,
        now=now,
    )

    # Expired outside default 300s tolerance
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header=timestamp,
        now=now + 301,
    )

    # Future skew outside tolerance
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header=timestamp,
        now=now - 301,
    )

    # Wrong secret, malformed timestamp, missing v1 prefix
    assert not verify_webhook_signature(
        payload=payload,
        secret="whsec_wrong",
        signature_header=f"v1={sig}",
        timestamp_header=timestamp,
        now=now,
    )
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header="2026-12-17T00:00:00Z",
        now=now,
    )
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=sig,
        timestamp_header=timestamp,
        now=now,
    )
    # Default real clock rejects old historical timestamp
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header="1577836800",
    )
    # Ensure time.time() path works cleanly with current timestamp
    fresh_ts = str(int(time.time()))
    fresh_sig = hmac.new(
        secret.encode("utf-8"),
        f"{fresh_ts}.".encode("ascii") + payload,
        hashlib.sha256,
    ).hexdigest()
    assert verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={fresh_sig}",
        timestamp_header=fresh_ts,
    )

    # Malformed non-ASCII signature and huge digit timestamps return False without raising
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header="v1=\u00e9",
        timestamp_header=timestamp,
        now=now,
    )
    assert not verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=f"v1={sig}",
        timestamp_header="9" * 4500,
        now=now,
    )


def test_updated_since_normalizes_utc_and_non_utc_datetimes_to_z() -> None:
    seen_updated_since: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            seen_updated_since.extend(qs.get("updated_since", []))
            payload = json.dumps(
                {
                    "data": [_sample_person()],
                    "pagination": {"has_more": False, "next_cursor": None, "limit": 10},
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            utc_dt = dt.datetime(2026, 6, 16, 9, 0, 0, tzinfo=dt.timezone.utc)
            cet_dt = dt.datetime(
                2026, 6, 16, 11, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=2))
            )
            client.people.list_people(updated_since=utc_dt)
            client.people.list_people(updated_since=cet_dt)

        assert seen_updated_since == ["2026-06-16T09:00:00Z", "2026-06-16T09:00:00Z"]
    finally:
        server.shutdown()


def test_default_timeout_and_no_implicit_429_retries() -> None:
    calls = 0

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            nonlocal calls
            calls += 1
            if "stall" in self.path:
                time.sleep(0.4)
                return
            payload = json.dumps(
                {
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests.",
                        "request_id": "req_429",
                    }
                }
            ).encode("utf-8")
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "1")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server, base_url = _start_server(Handler)
    try:
        with HollyHrClient(token="hhr_test_123", base_url=base_url) as client:
            assert client.api_client._default_timeout == DEFAULT_TIMEOUT_SECONDS
            with pytest.raises(HollyHrApiError) as exc_info:
                client.people.list_people(limit=5)
            assert exc_info.value.status == 429
            assert exc_info.value.code == "rate_limited"
            assert exc_info.value.rate_limit is not None
            assert exc_info.value.rate_limit.retry_after == "1"
            assert calls == 1

        with HollyHrClient(token="hhr_test_123", base_url=base_url, timeout=0.08) as short_client:
            with pytest.raises((urllib3.exceptions.HTTPError, TimeoutError)):
                short_client.people.list_people(cursor="stall")
    finally:
        server.shutdown()


def test_idempotency_key_validates_prefix() -> None:
    with pytest.raises(ValueError):
        create_idempotency_key("a" * 219)
    with pytest.raises(ValueError):
        create_idempotency_key("bad prefix")
    with pytest.raises(ValueError):
        create_idempotency_key("caf\u00e9")


def test_partial_update_models_distinguish_omitted_fields_from_explicit_null() -> None:
    # Omitted preferred_name must not be serialized as null (which would clear it on PATCH).
    from_json_omitted = models.UpdatePersonRequest.from_json('{"first_name":"Anne"}')
    assert from_json_omitted is not None
    assert from_json_omitted.to_dict() == {"first_name": "Anne"}

    from_dict_omitted = models.UpdatePersonRequest.from_dict({"first_name": "Anne"})
    assert from_dict_omitted is not None
    assert from_dict_omitted.to_dict() == {"first_name": "Anne"}

    # Explicit null must still be serialized so callers can intentionally clear a nullable field.
    from_json_null = models.UpdatePersonRequest.from_json(
        '{"first_name":"Anne","preferred_name":null}'
    )
    assert from_json_null is not None
    assert from_json_null.to_dict() == {"first_name": "Anne", "preferred_name": None}

    from_dict_null = models.UpdatePersonRequest.from_dict(
        {"first_name": "Anne", "preferred_name": None}
    )
    assert from_dict_null is not None
    assert from_dict_null.to_dict() == {"first_name": "Anne", "preferred_name": None}

    # Same guarantee for UpdateEmploymentRequest (many nullable fields).
    employment_update = models.UpdateEmploymentRequest.from_json(
        '{"start_date":"2026-02-01","job_title":"People Lead"}'
    )
    assert employment_update is not None
    assert employment_update.to_dict() == {
        "start_date": dt.date(2026, 2, 1),
        "job_title": "People Lead",
    }


def test_debug_log_leaves_out_keys_and_personal_data(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            person = _sample_person("per_ab6q2t5wy9rx", "Mayabelle")
            page = {"limit": 50, "has_more": False, "next_cursor": None}
            is_list = urlparse(self.path).path.endswith("/people")
            payload = {"data": [person], "pagination": page} if is_list else {"data": person}
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = _reply
        do_PATCH = _reply

        def log_message(self, format: str, *args: Any) -> None:
            return

    server, base_url = _start_server(Handler)
    client = HollyHrClient(
        token="hhr_test_secret",
        base_url=base_url,
        default_headers={"X-Proxy-Key": "proxy_secret"},
    )
    config = client.api_client.configuration
    try:
        config.debug = True
        client.people.list_people(search="Mayabelle")
        client.people.update_person(
            "per_ab6q2t5wy9rx",
            idempotency_key="idem_debug_log",
            if_match='"v1"',
            update_person_request=models.UpdatePersonRequest(preferred_name="Mayabelle"),
        )
    finally:
        config.debug = False
        server.shutdown()

    assert [record.getMessage() for record in caplog.records] == [
        "hollyhr: GET /api/v1/people answered 200",
        "hollyhr: PATCH /api/v1/people/per_ab6q2t5wy9rx answered 200",
    ]
    printed = capfd.readouterr()
    assert printed.out + printed.err == ""
