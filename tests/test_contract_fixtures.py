"""Contract fixture tests proving the Python SDK and examples against OpenAPI v1."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
import yaml

from hollyhr import HollyHrClient, create_idempotency_key, models

SDK_ROOT = Path(__file__).resolve().parents[1]
# The public repository keeps the contract in its own openapi/ folder.
_PUBLIC_OPENAPI_PATH = SDK_ROOT / "openapi" / "openapi.v1.yaml"
OPENAPI_PATH = (
    _PUBLIC_OPENAPI_PATH
    if _PUBLIC_OPENAPI_PATH.exists()
    else SDK_ROOT.parents[1] / "docs" / "api" / "openapi.v1.yaml"
)

PERSON_ID = "per_7k3m9q2vx6rt"
PERSON_ID_2 = "per_8m4n0r3wy7sv"


def _sample_person(person_id: str, preferred_name: str | None = None) -> dict[str, Any]:
    return {
        "id": person_id,
        "work_email": f"{person_id}@example.com",
        "first_name": "Maya",
        "preferred_name": preferred_name,
        "last_name": "Patel",
        "display_name": preferred_name or "Maya Patel",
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
    }


def _contract_problems(
    contract: dict[str, Any],
    *,
    method: str,
    raw_path: str,
    headers: dict[str, str],
    body_text: str,
) -> list[str]:
    parsed = urlparse(raw_path)
    if not parsed.path.startswith("/api/v1/"):
        return [f"{parsed.path} is not under /api/v1"]
    route_path = parsed.path[len("/api/v1") :]

    paths = contract.get("paths", {})
    matched_op: dict[str, Any] | None = None
    for template in sorted(paths.keys(), key=lambda item: len(item.split("{"))):
        pattern = "^" + re.sub(r"\{[^}]+\}", "[^/]+", template) + "$"
        if re.match(pattern, route_path):
            matched_op = paths[template].get(method.lower())
            break
    if not matched_op:
        return [f"no {method} {route_path} in OpenAPI contract"]

    problems: list[str] = []
    params = matched_op.get("parameters", [])
    lower_headers = {k.lower(): v for k, v in headers.items()}

    if not lower_headers.get("authorization", "").startswith("Bearer "):
        problems.append("missing Bearer Authorization header")

    query = parse_qs(parsed.query)
    allowed_query = {p["name"] for p in params if p.get("in") == "query"}
    for name in query:
        if name not in allowed_query:
            problems.append(f"unknown query parameter {name}")

    for param in params:
        if param.get("in") == "header" and param.get("required"):
            if param["name"].lower() not in lower_headers:
                problems.append(f"missing required header {param['name']}")

    requires_if_match = any(
        p.get("in") == "header" and p.get("name") == "HollyHR-Resource-If-Match"
        for p in params
    )
    if requires_if_match:
        if "if-match" not in lower_headers and "hollyhr-resource-if-match" not in lower_headers:
            problems.append("missing header If-Match or HollyHR-Resource-If-Match")

    req_schema = (
        matched_op.get("requestBody", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema")
    )
    if req_schema and "$ref" in req_schema:
        ref_name = req_schema["$ref"].rsplit("/", 1)[-1]
        req_schema = contract.get("components", {}).get("schemas", {}).get(ref_name, {})

    body = json.loads(body_text) if body_text else {}
    if isinstance(body, dict) and req_schema:
        allowed_props = req_schema.get("properties", {})
        for field in body:
            if field not in allowed_props:
                problems.append(f"unknown body field {field}")
        for required in req_schema.get("required", []):
            if required not in body:
                problems.append(f"missing body field {required}")

    return problems


@pytest.mark.skipif(
    not OPENAPI_PATH.exists(),
    reason="OpenAPI contract not present in standalone mirror",
)
def test_sdk_and_examples_against_openapi_contract_server(tmp_path: Path) -> None:
    contract = yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))
    recorded_problems: list[tuple[str, list[str]]] = []

    class ContractHandler(BaseHTTPRequestHandler):
        def _handle(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body_text = self.rfile.read(length).decode("utf-8") if length else ""
            headers = {k: v for k, v in self.headers.items()}
            problems = _contract_problems(
                contract,
                method=method,
                raw_path=self.path,
                headers=headers,
                body_text=body_text,
            )
            recorded_problems.append((f"{method} {self.path}", problems))
            if problems:
                err = json.dumps(
                    {
                        "error": {
                            "code": "invalid_request",
                            "message": "; ".join(problems),
                            "request_id": "req_contract_err",
                        }
                    }
                ).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(err)
                return

            parsed = urlparse(self.path)
            etag = f'"{parsed.path}"'
            if method == "GET" and self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("HollyHR-Resource-ETag", etag)
                self.send_header("X-Request-Id", "req_contract_304")
                self.end_headers()
                return

            if parsed.path == "/api/v1/me":
                resp_body: dict[str, Any] = {
                    "data": {
                        "organisation": {"id": "org_7k3m9q2vx6rt"},
                        "api_key": {"key_id": "ak_test", "scopes": ["people:read", "people:write"]},
                        "environment": {"type": "sandbox", "sandbox": True},
                        "actor": {"type": "api_key", "key_id": "ak_test"},
                    }
                }
            elif parsed.path == "/api/v1/people" and method == "GET":
                query = parse_qs(parsed.query)
                if query.get("cursor") == ["cur_page_2"]:
                    resp_body = {
                        "data": [_sample_person(PERSON_ID_2)],
                        "pagination": {"has_more": False, "next_cursor": None, "limit": 50},
                    }
                else:
                    resp_body = {
                        "data": [_sample_person(PERSON_ID)],
                        "pagination": {"has_more": True, "next_cursor": "cur_page_2", "limit": 50},
                    }
            elif parsed.path == f"/api/v1/people/{PERSON_ID}" and method == "PATCH":
                req_json = json.loads(body_text)
                resp_body = {
                    "data": _sample_person(PERSON_ID, preferred_name=req_json.get("preferred_name"))
                }
            else:
                resp_body = {"data": _sample_person(PERSON_ID)}

            encoded = json.dumps(resp_body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("HollyHR-Resource-ETag", etag)
            self.send_header("X-Request-Id", "req_contract_ok")
            self.send_header("RateLimit-Limit", "120")
            self.send_header("RateLimit-Remaining", "118")
            self.send_header("RateLimit-Reset", "60")
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_PATCH(self) -> None:  # noqa: N802
            self._handle("PATCH")

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server = HTTPServer(("127.0.0.1", 0), ContractHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}/api/v1"

    try:
        # 1. Direct SDK flow: /me, list + paginate, conditional read, conditional write
        with HollyHrClient(token="hhr_test_contract", base_url=base_url) as client:
            me = client.meta.get_api_principal()
            assert me.data.organisation.id == "org_7k3m9q2vx6rt"
            assert me.data.environment.sandbox is True

            people = list(
                client.paginate(lambda cursor: client.people.list_people(limit=50, cursor=cursor))
            )
            assert [p.id for p in people] == [PERSON_ID, PERSON_ID_2]

            read_resp = client.people.get_person_with_http_info(PERSON_ID)
            etag = client.response_metadata(read_resp).etag
            assert etag == f'"/api/v1/people/{PERSON_ID}"'

            unchanged = client.get_if_modified(
                lambda: client.people.get_person_with_http_info(PERSON_ID, if_none_match=etag)
            )
            assert unchanged.modified is False
            assert unchanged.status == 304

            updated = client.people.update_person(
                person_id=PERSON_ID,
                idempotency_key=create_idempotency_key("contract_update"),
                if_match=etag,
                update_person_request=models.UpdatePersonRequest(preferred_name="Addie"),
            )
            assert updated.data.preferred_name == "Addie"

        # 2. Run every packaged CLI example against the contract server
        base_env = {
            **os.environ,
            "PYTHONPATH": str(SDK_ROOT / "src"),
            "HOLLYHR_API_TOKEN": "hhr_test_contract",
            "HOLLYHR_API_BASE_URL": base_url,
            "HOLLYHR_PERSON_ID": PERSON_ID,
            "HOLLYHR_PREFERRED_NAME": "Addie",
        }
        for script_name in ("first_call.py", "paginate_people.py", "safe_update_person.py"):
            proc = subprocess.run(
                [sys.executable, str(SDK_ROOT / "examples" / script_name)],
                env=base_env,
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            assert proc.returncode == 0, f"{script_name} failed:\n{proc.stdout}\n{proc.stderr}"

        # 3. Run webhook signature example with a freshly signed payload file
        payload_file = tmp_path / "webhook.json"
        payload_bytes = b'{"id":"evt_contract","type":"webhook.test"}'
        payload_file.write_bytes(payload_bytes)
        ts = str(int(time.time()))
        secret = "whsec_contract_test"
        sig = hmac.new(
            secret.encode("utf-8"),
            f"{ts}.".encode("ascii") + payload_bytes,
            hashlib.sha256,
        ).hexdigest()
        webhook_proc = subprocess.run(
            [sys.executable, str(SDK_ROOT / "examples" / "verify_webhook_signature.py")],
            env={
                **base_env,
                "HOLLYHR_WEBHOOK_SECRET": secret,
                "HOLLYHR_WEBHOOK_PAYLOAD_PATH": str(payload_file),
                "HOLLYHR_WEBHOOK_SIGNATURE": f"v1={sig}",
                "HOLLYHR_WEBHOOK_TIMESTAMP": ts,
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert webhook_proc.returncode == 0, webhook_proc.stdout + webhook_proc.stderr
        assert "valid" in webhook_proc.stdout.lower()

        assert recorded_problems, "Expected contract server to receive requests"
        failures = [(req, probs) for req, probs in recorded_problems if probs]
        assert failures == [], f"OpenAPI contract violations: {failures}"
    finally:
        server.shutdown()
