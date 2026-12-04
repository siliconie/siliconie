"""The one error shape. Every refusal a client sees is a ``KernelError`` with a stable code and an HTTP status.
Internal details never reach the client.

Codes are stable and meant for programs; messages are for people and are translated into the caller's language
(``Request.locale``) when the error is written out. Give a message with ``gettext_lazy`` so it can be translated.
"""
from __future__ import annotations

from typing import Any, Mapping

from django.utils.translation import gettext_lazy as _


class ConfigurationError(Exception):
    """The framework is set up wrongly: a missing plug-in, a duplicate name, an undeclared permission.
    Raised at start-up or first use; never shown to a client."""


class KernelError(Exception):
    code = "error"
    status = 500
    message: Any = _("Something went wrong.")

    def __init__(self, message: Any = None, *, code: str | None = None,
                 fields: Mapping[str, str] | None = None) -> None:
        self.message = message or type(self).message
        self.code = code or type(self).code
        self.fields = dict(fields or {})
        self.decided_by = ""  # set by the pipeline when an authorizer refused
        self.locale = ""  # set by the pipeline: the language the caller asked for
        super().__init__(self.message)

    def __str__(self) -> str:
        return str(self.message)

    def text(self, locale: str | None = None) -> str:
        """The message in ``locale`` (or the caller's language), falling back to English."""
        from django.utils import translation

        locale = locale or self.locale
        if not locale:
            return str(self.message)
        with translation.override(locale):
            return str(self.message)

    def to_dict(self, request_id: Any = None, locale: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "status": self.status, "message": self.text(locale)}
        if self.fields:
            body["fields"] = dict(self.fields)
        if request_id is not None:
            body["request_id"] = str(request_id)
        return {"error": body}


class Unauthenticated(KernelError):
    code, status, message = "unauthenticated", 401, _("Sign in to continue.")


class NotEntitled(KernelError):
    code, status, message = "not_entitled", 402, _("This is not included for this container.")


class Forbidden(KernelError):
    code, status, message = "forbidden", 403, _("You are not allowed to do this.")


class NotFound(KernelError):
    code, status, message = "not_found", 404, _("Not found.")


class Conflict(KernelError):
    code, status, message = "conflict", 409, _("This conflicts with the current state.")


class Invalid(KernelError):
    code, status, message = "invalid", 422, _("Some fields are not valid.")


class Limited(KernelError):
    code, status, message = "limited", 429, _("Too many requests. Try again later.")
