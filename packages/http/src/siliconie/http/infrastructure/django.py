"""The Django view and the settings it reads.

    # settings.py
    SILICONIE_HTTP = {
        "default_container": "myproject.containers.platform_root",  # a callable's path, or a container id
        "cookie_secure": True,       # send cookies over HTTPS only (browsers treat localhost as secure)
        "cookie_domain": None,       # share cookies with sub-domains, such as ".example.com"
        "cookie_path": "/",
        "trust_forwarded_for": False,  # read the caller's address from X-Forwarded-For (behind a proxy you run)
    }

    # urls.py
    path("api/v1/", include("siliconie.http.urls")),
"""
from __future__ import annotations

from typing import Any, Callable

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.utils.module_loading import import_string
from django.views.decorators.csrf import csrf_exempt

from ..application import files as transfers, hooks
from ..application.transport import Config, handle
from ..domain.protocol import Answer, Call


def options() -> dict[str, Any]:
    return dict(getattr(settings, "SILICONIE_HTTP", {}) or {})


def config() -> Config:
    opts = options()
    languages = tuple(code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")]))
    default = (getattr(settings, "LANGUAGE_CODE", "en") or "en").split("-")[0]
    return Config(default_container=_container(opts.get("default_container")),
                  languages=languages or ("en",), default_language=default)


def _container(value: Any) -> Callable[[], Any] | None:
    if not value:
        return None
    if callable(value):
        return value
    if isinstance(value, str) and "." in value:
        return import_string(value)
    return lambda: value


def _address(request: HttpRequest) -> str:
    if options().get("trust_forwarded_for"):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


@csrf_exempt  # the transport checks its own CSRF header; it never reads Django's session
def operation(request: HttpRequest, audience: str, name: str) -> JsonResponse:
    try:
        body = request.body
    except RequestDataTooBig:
        return respond(Answer(413, {"error": {"code": "too_large", "status": 413,
                                              "message": "The request is too large."}}))
    call = Call(
        audience=audience, operation=name, method=request.method or "", content_type=request.content_type or "",
        body=body, headers={k.lower(): v for k, v in request.headers.items()},
        cookies=dict(request.COOKIES), address=_address(request))
    return respond(handle(call, config()))


@csrf_exempt  # outside services cannot hold a CSRF token; the receiving package checks each request itself
def hook(request: HttpRequest, name: str) -> HttpResponse:
    try:
        body = request.body
    except RequestDataTooBig:
        return HttpResponse(status=413)
    status = hooks.receive(name, request.method or "", body, {k.lower(): v for k, v in request.headers.items()},
                           request.GET.dict(), config().default_container)
    response = HttpResponse(status=status)
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt  # the link's signed token is the permission; there is no session to forge
def files(request: HttpRequest, name: str, token: str) -> HttpResponse:
    method = request.method or ""
    if method in ("GET", "HEAD"):
        found = transfers.send(name, token)
        if isinstance(found, int):
            return _bare(found)
        response = FileResponse(found.stream, as_attachment=not found.inline, filename=found.filename or "file",
                                content_type=found.content_type or "application/octet-stream")
        if found.size is not None:
            response["Content-Length"] = str(found.size)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        response["Cross-Origin-Resource-Policy"] = "same-site"
        return response
    try:
        length = int(request.META.get("CONTENT_LENGTH") or "")
    except ValueError:
        length = None
    return _bare(transfers.receive(name, token, method, request, length, request.content_type or ""))


def _bare(status: int) -> HttpResponse:
    response = HttpResponse(status=status)
    response["Cache-Control"] = "no-store"
    return response


def respond(answer: Answer) -> JsonResponse:
    opts = options()
    response = JsonResponse(answer.body, status=answer.status)
    response["Cache-Control"] = "no-store"
    for name, value in answer.headers.items():
        response[name] = value
    secure, domain, path = opts.get("cookie_secure", True), opts.get("cookie_domain"), opts.get("cookie_path", "/")
    for cookie in answer.set_cookies:
        response.set_cookie(cookie.name, cookie.value, httponly=cookie.http_only, secure=secure,
                            samesite="Strict", domain=domain, path=path)
    for name in answer.clear_cookies:
        response.delete_cookie(name, path=path, domain=domain, samesite="Strict")
    return response
