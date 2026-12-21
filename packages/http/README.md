# siliconie-http

The Siliconie Framework's HTTP transport. Every operation any installed package declares is reachable at one
endpoint, and runs through the same kernel pipeline as every other channel: authentication, authorization,
limits and audit are the kernel's, not this package's.

    POST /api/v1/{audience}/{operation}
    Content-Type: application/json

    {"limit": 50}

Answers are `{"data": ..., "request_id": ...}`, or `{"error": {"code", "status", "message", "fields"?}}` with the
error's HTTP status.

| Header | Use |
| --- | --- |
| `Siliconie-Container` | The container the call runs in. Optional when `default_container` is set. |
| `Authorization` | `Bearer <session token>` or `Key <api key>`, for programs. |
| `Siliconie-Session: cookie` | For browsers: a session token is kept in an httpOnly, SameSite=Strict cookie and never reaches script. |
| `Siliconie-CSRF` | The value of the `siliconie_csrf` cookie. Required on every call that uses the session cookie. |
| `Idempotency-Key` | Replays a command's first answer instead of running it twice. |
| `Accept-Language` | The language of error messages, from Django's `LANGUAGES`. |

## Set up

    INSTALLED_APPS = [..., "siliconie.http"]
    SILICONIE_HTTP = {"default_container": "myproject.containers.platform_root"}

    urlpatterns = [path("api/v1/", include("siliconie.http.urls"))]

## TypeScript SDK

    manage.py siliconie_sdk --out web/packages/sdk/src/operations.ts
    manage.py siliconie_sdk --out web/packages/sdk/src/operations.ts --check   # in CI

The file holds an input and an output type for every operation, an `Operations` map a typed client is built on,
and the same facts as a value for run time.

## Dart SDK

    manage.py siliconie_sdk --dart --out lib/sdk/generated/operations.dart

For Flutter apps: one class per package and one method per operation, its input as typed named parameters
(`ops.pos.saleCreate(reference: 'till-1', lines: [...])`). The file depends on nothing: the app passes a
`SiliconieCall` that sends `POST /api/v1/{audience}/{operation}` over its own HTTP client and answers the body's
`data`. Outputs are maps and lists as decoded from JSON. A field left out (null) is not sent, so its default applies.

Licensed under Apache-2.0.
