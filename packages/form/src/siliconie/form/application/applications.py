"""Application forms: a template that needs approval can ask the person who builds it to answer a form first.
Staff then see the answers beside the build. The applicant changes their answer when staff send the build back."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, NotFound, Unauthenticated
from siliconie.kernel.isolation import system_context
from siliconie.kernel.pipeline import isolate

from ..domain import insights, questions
from ..domain.entities import Form
from . import forms
from .ports import store

KEY = "form.application"


def _missing() -> Conflict:
    return Conflict("This template's application form is missing.", code="application_form_missing")


def _form_id(options: Any) -> UUID:
    """The form a template's options name, as ``{"form": id}``."""
    raw = options.get("form") if isinstance(options, dict) else None
    try:
        return UUID(str(raw))
    except ValueError:
        raise _missing() from None


@contextmanager
def _there(ctx: Context, form_id: UUID) -> Iterator[None]:
    """Work in the place the form belongs to: an application form lives in another place than the one the builder
    or staff work in. The caller's own place is put back afterwards."""
    with system_context():
        home = store().forms.home(form_id)
    if home is None:
        isolate(ctx)
        raise _missing()
    with system_context(home):
        yield
    isolate(ctx)


def _form(form_id: UUID) -> Form:
    """The published form, read in its own place."""
    found = store().forms.get(form_id)
    if found is None or not found.version:
        raise _missing()
    return found


def check(ctx: Context, options: Any) -> None:
    """The builder answered the application form."""
    form_id = _form_id(options)
    with _there(ctx, form_id):
        form = _form(form_id)
        found = None if ctx.actor.anonymous else store().responses.latest(form.id, ctx.actor.id)
    if ctx.actor.anonymous:
        raise Unauthenticated(code="sign_in_to_answer")
    if found is None:
        raise Forbidden("Answer the application form first.", code="application_unanswered")


def evidence(ctx: Context, options: Any, person: UUID) -> dict[str, Any] | None:
    """Which answer the build was asked with."""
    form_id = _form_id(options)
    with _there(ctx, form_id):
        form = _form(form_id)
        found = store().responses.latest(form.id, person)
    return {"form": str(form.id), "response": str(found.id)} if found is not None else None


def show(ctx: Context, kept: dict[str, Any]) -> list[dict[str, Any]]:
    """The answers, question by question, as they stand now: an applicant sent back changes their answer, and
    staff see the change. Questions the answer skipped are left out."""
    try:
        form_id, response_id = UUID(kept["form"]), UUID(kept["response"])
        with _there(ctx, form_id):
            form = forms.get(form_id)
            response = store().responses.get(form.id, response_id)
            asked = questions.questions_of(forms.version(form, response.version).questions) if response else []
    except (KeyError, ValueError, NotFound, Conflict):  # a removed form or answer shows as nothing
        return []
    if response is None:
        return []
    return [{"label": q.label, "value": insights.readable(q, response.answers.get(q.id)), "question": q.id,
             "type": q.type}
            for q in asked if questions.shown(q, response.answers)]


def asks(ctx: Context, options: Any) -> dict[str, Any] | None:
    """The form to answer before building: its id, title and the place that owns it."""
    try:
        form_id = _form_id(options)
        with _there(ctx, form_id):
            form = _form(form_id)
    except Conflict:
        return None
    return {"form": str(form.id), "title": form.title, "container": str(form.container_id)}
