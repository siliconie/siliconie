"""Answering a form. Anyone may call these; the form's audience decides who gets through."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, message_text, query

from ..application import answers
from . import shapes

GIVE = "form.response.give"
PERMISSIONS = [GIVE]
SUBMIT_LIMIT = (Limit(30, 60, per="address"),)


@dataclass
class Open:
    id: UUID


@query("form.fill.open", permission=GIVE, anonymous=True)
def open_form(ctx: Context, data: Open) -> dict[str, Any]:
    """A published form's questions, ready to answer, and your earlier answer when you may change it."""
    found = answers.opening(ctx, data.id)
    reason = found["taking"]
    if reason is None and found["answered"] and not found["form"].editable:
        reason = "already_answered"
    out = shapes.to_answer(found["form"], found["version"], reason, found["earlier"], found["answered"])
    out["reason_message"] = message_text(reason, ctx.locale) if reason else ""
    return out


@dataclass
class Submit:
    id: UUID
    version: int
    answers: dict[str, Any]


@command("form.fill.submit", permission=GIVE, anonymous=True, limits=SUBMIT_LIMIT)
def submit(ctx: Context, data: Submit) -> dict[str, Any]:
    """Send your answers to the version you were shown."""
    form, response = answers.submit(ctx, data.id, data.version, data.answers)
    return {"id": response.id, "confirmation": form.confirmation, "submitted_at": response.submitted_at,
            "updated_at": response.updated_at}


OPERATIONS = [open_form, submit]
