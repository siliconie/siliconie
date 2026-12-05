"""The one error shape. Every refusal a client sees is a ``KernelError`` with a stable code and an HTTP status.
Internal details never reach the client.

Codes are stable and meant for programs; messages are for people and are translated into the caller's language
(``Request.locale``) when the error is written out. Give a message with ``gettext_lazy`` so it can be translated.

A package explains its codes once, in its manifest (``messages`` for error codes, ``field_messages`` for the codes
in ``fields``), so an error raised with only a code still reaches people as a sentence, and every client shows
the same words. Each refused field is written out twice: its code in ``fields``, its sentence in
``field_messages``.
"""
from __future__ import annotations

from typing import Any, Mapping

from django.utils.translation import gettext_lazy as _


class ConfigurationError(Exception):
    """The framework is set up wrongly: a missing plug-in, a duplicate name, an undeclared permission.
    Raised at start-up or first use; never shown to a client."""


# Filled from manifests by packages.install: code -> message, for error codes and for field codes.
messages: dict[str, Any] = {}
field_messages: dict[str, Any] = {}
FIELD_FALLBACK = _("This value is not valid.")


def explain(table: dict[str, Any], package: str, entries: Mapping[str, Any]) -> None:
    """Add a package's messages. Two packages may explain the same code only in the same words."""
    for code, text in entries.items():
        known = table.get(code)
        if known is not None and str(known) != str(text):
            raise ConfigurationError(f"{package}: the code {code!r} is already explained differently")
        table[code] = text


def in_language(locale: str | None, message: Any) -> str:
    """A text (often lazy) in the caller's language."""
    from django.utils import translation

    if not locale:
        return str(message)
    with translation.override(locale):
        return str(message)


def message_text(code: str, locale: str | None = None) -> str:
    """What an error code means, for people, as an answer would say it: for showing why something cannot happen
    without refusing the call, such as why a form takes no answers now."""
    found = messages.get(code)
    return in_language(locale, found) if found is not None else code


def field_text(code: str, locale: str | None = None) -> str:
    """What a field code means, for people. Text a check wrote itself (it has spaces) is kept as it is."""
    found = field_messages.get(code)
    if found is not None:
        return in_language(locale, found)
    return code if " " in code else in_language(locale, FIELD_FALLBACK)


class KernelError(Exception):
    code = "error"
    status = 500
    message: Any = _("Something went wrong.")

    def __init__(self, message: Any = None, *, code: str | None = None,
                 fields: Mapping[str, str] | None = None) -> None:
        self.given = message
        self.code = code or type(self).code
        self.message = message or messages.get(self.code) or type(self).message
        self.fields = dict(fields or {})
        self.decided_by = ""  # set by the pipeline when an authorizer refused
        self.locale = ""  # set by the pipeline: the language the caller asked for
        super().__init__(self.message)

    def __str__(self) -> str:
        return str(self.message)

    def text(self, locale: str | None = None) -> str:
        """The message in ``locale`` (or the caller's language), falling back to English: the one given, or
        the one a package wrote for the code, or the class's own."""
        return in_language(locale or self.locale, self.given or messages.get(self.code) or type(self).message)

    def to_dict(self, request_id: Any = None, locale: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "status": self.status, "message": self.text(locale)}
        if self.fields:
            body["fields"] = dict(self.fields)
            body["field_messages"] = {f: field_text(c, locale or self.locale) for f, c in self.fields.items()}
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
