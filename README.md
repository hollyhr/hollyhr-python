# HollyHR Python SDK

Official Python SDK for the HollyHR REST API v1, generated from the versioned
OpenAPI contract (`openapi/openapi.v1.yaml`) using pinned
[OpenAPI Generator](https://openapi-generator.tech/) `v7.28.0` with a thin
idiomatic wrapper for auth, pagination, typed errors, idempotency keys,
write-safe ETags, and webhook signature verification.

- [Developer documentation](https://developers.hollyhr.com/python-sdk)
- [API reference](https://developers.hollyhr.com/reference)
- [Source and issues](https://github.com/hollyhr/hollyhr-python)
- [OpenAPI contract](https://developers.hollyhr.com/openapi.v1.yaml)

## Why OpenAPI Generator

HollyHR uses one open-source, Apache-2.0 generator (`openapitools/openapi-generator-cli`
pinned to `v7.28.0`) for both the Python and Go SDKs so both languages stay
aligned with the same contract in CI with zero paid generator lock-in
and clean, standard runtimes (Pydantic v2 + `urllib3` in Python; standard-library
`net/http` in Go). All REST v1 operations and models live under
`hollyhr._generated`; the hand-written layer is kept intentionally thin
(`client.py`, `errors.py`, `idempotency.py`, `webhooks.py`).

## Install

Requires Python 3.10 or later.

Install [`hollyhr` from PyPI](https://pypi.org/project/hollyhr/):

```bash
pip install hollyhr
# or
uv add hollyhr
```

## First call

Set your API key and base URL (defaults to `https://app.hollyhr.com/api/v1`; for
the hosted sandbox use `https://sandbox.hollyhr.com/api/v1` with an `hhr_test_`
token):

```bash
export HOLLYHR_API_TOKEN="hhr_live_..."
export HOLLYHR_API_BASE_URL="https://app.hollyhr.com/api/v1"
```

```python
import os
from hollyhr import DEFAULT_BASE_URL, HollyHrApiError, HollyHrClient

with HollyHrClient(
    token=os.environ["HOLLYHR_API_TOKEN"],
    base_url=os.environ.get("HOLLYHR_API_BASE_URL", DEFAULT_BASE_URL),
) as client:
    try:
        response = client.people.list_people_with_http_info(limit=10)
    except HollyHrApiError as exc:
        print(exc.status, exc.code, exc.reason, exc.required_scope, exc.request_id)
        raise

    meta = client.response_metadata(response)
    print(meta.request_id, meta.rate_limit, len(response.data.data))
```

Runnable example:

```bash
python3 examples/first_call.py
```

## Pagination

Walk any cursor-paginated list endpoint with `client.paginate(...)`:

```python
for person in client.paginate(
    lambda cursor: client.people.list_people(limit=50, cursor=cursor)
):
    print(person.id, person.display_name, person.status_code)
```

`GET /people` and other person-scoped reads include active people, suspended
people, and leavers (as well as people without a HollyHR sign-in). Filter on
`person.status_code == "active"` when you want active employment only.

Runnable example:

```bash
python3 examples/paginate_people.py
```

## Safe writes and conditional reads

Use `create_idempotency_key(...)` for writes and `If-Match` from
`client.response_metadata(response).etag` for conditional updates.
`response_metadata(...).etag` prefers `HollyHR-Resource-ETag`, falls back to a
strong `ETag`, and never exposes a weak `W/` cache ETag as write-safe.
`response_metadata(...).replayed` is `True` when `Idempotency-Replayed: true` is
returned.

```python
from hollyhr import create_idempotency_key, models

current = client.people.get_person_with_http_info(person_id)
etag = client.response_metadata(current).etag
if not etag:
    raise RuntimeError("No write-safe validator returned; nothing was changed.")

updated = client.people.update_person_with_http_info(
    person_id=person_id,
    idempotency_key=create_idempotency_key("update_person"),
    if_match=etag,
    update_person_request=models.UpdatePersonRequest(preferred_name="Addie"),
)
```

For conditional reads that may return HTTP `304 Not Modified` without raising:

```python
check = client.get_if_modified(
    lambda: client.people.get_person_with_http_info(person_id, if_none_match=etag)
)
if not check.modified:
    print("Not modified (304)", check.metadata.etag)
else:
    print(check.data.data.display_name)
```

Runnable example:

```bash
export HOLLYHR_PERSON_ID="per_..."
python3 examples/safe_update_person.py
```

## Error handling

Every non-2xx response raises `HollyHrApiError` (a subclass of the generated
`ApiException`) with structured fields parsed from HollyHR's error envelope:

- `exc.status` — HTTP status code (`400`, `401`, `403`, `404`, `409`, `412`, `429`, ...)
- `exc.code` — stable error code (e.g. `permission_denied`, `precondition_failed`)
- `exc.reason` — optional machine-readable reason (e.g. `scope_missing`, `plan_required`)
- `exc.required_scope` — exact scope needed when `reason == "scope_missing"`
- `exc.request_id` — request correlation id for support
- `exc.details` — field-level validation issues when present
- `exc.rate_limit` — parsed `RateLimit` headers (`limit`, `remaining`, `reset`, `retry_after`)

## Webhook signatures

Verify incoming deliveries before JSON parsing using `verify_webhook_signature`.
It uses constant-time HMAC-SHA256 comparison, supports secret rotation (multiple
comma-separated `v1=` signatures), and refuses deliveries older than 5 minutes
by default:

```python
from hollyhr import verify_webhook_signature

valid = verify_webhook_signature(
    payload=raw_body_bytes,
    secret=os.environ["HOLLYHR_WEBHOOK_SECRET"],
    signature_header=request.headers.get("HollyHR-Webhook-Signature", ""),
    timestamp_header=request.headers.get("HollyHR-Webhook-Timestamp", ""),
)
if not valid:
    return Response(status_code=401)
```

Runnable example:

```bash
export HOLLYHR_WEBHOOK_SECRET="whsec_..."
export HOLLYHR_WEBHOOK_PAYLOAD_PATH="./payload.json"
export HOLLYHR_WEBHOOK_SIGNATURE="v1=..."
export HOLLYHR_WEBHOOK_TIMESTAMP="1781766000" # the delivery's, under 5 minutes old
python3 examples/verify_webhook_signature.py
```

## Testing

From a clone of [the source repository](https://github.com/hollyhr/hollyhr-python),
in a virtual environment:

```bash
python -m pip install -e ".[dev]"
ruff check src/hollyhr examples tests
pytest
```

HollyHR generates `hollyhr._generated` from the OpenAPI contract for each
release, so don't edit it by hand.

## Stability

REST API v1 is stable: apart from operations marked beta, changes within v1 are
additive and v1 keeps running for at least 12 months after v2 is generally
available. Generated models preserve unknown additive response fields in
`additional_properties`.
