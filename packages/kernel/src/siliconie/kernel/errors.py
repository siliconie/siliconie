"""The one error shape. Every refusal a client sees is a ``KernelError`` with a stable code and an HTTP status.
Internal details never reach the client."""
from __future__ import annotations

from typing import Any, Mapping


class ConfigurationError(Exception):
    """The framework is set up wrongly: a missing plug-in, a duplicate name, an undeclared permission.
    Raised at start-up or first use; never shown to a client."""


class KernelError(Exception):
    code = "error"
    status = 500
    message = "Something went wrong."

    def __init__(self, message: str | None = None, *, code: str | None = None,
                 fields: Mapping[str, str] | None = None) -> None:
        self.message = message or type(self).message
        self.code = code or type(self).code
        self.fields = dict(fields or {})
        self.decided_by = ""  # set by the pipeline when an authorizer refused
        super().__init__(self.message)

    def to_dict(self, request_id: Any = None) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "status": self.status, "message": self.message}
        if self.fields:
            body["fields"] = dict(self.fields)
        if request_id is not None:
            body["request_id"] = str(request_id)
        return {"error": body}


class Unauthenticated(KernelError):
    code, status, message = "unauthenticated", 401, "Sign in to continue."


class NotEntitled(KernelError):
    code, status, message = "not_entitled", 402, "This is not included for this container."


class Forbidden(KernelError):
    code, status, message = "forbidden", 403, "You are not allowed to do this."


class NotFound(KernelError):
    code, status, message = "not_found", 404, "Not found."


class Conflict(KernelError):
    code, status, message = "conflict", 409, "This conflicts with the current state."


class Invalid(KernelError):
    code, status, message = "invalid", 422, "Some fields are not valid."


class Limited(KernelError):
    code, status, message = "limited", 429, "Too many requests. Try again later."
