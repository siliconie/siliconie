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
    if reason is None and found["answered"] and not found["form"].editable and not found["payment_failed"]:
        reason = "already_answered"
    out = shapes.to_answer(found["form"], found["version"], reason, found["earlier"], found["answered"],
                           answers.files_of(ctx, found["earlier"]) if found["earlier"] else {})
    out["reason_message"] = message_text(reason, ctx.locale) if reason else ""
    return out


@dataclass
class Submit:
    id: UUID
    version: int
    answers: dict[str, Any]
    return_url: str = ""  # where a card payment's page sends the payer back


@command("form.fill.submit", permission=GIVE, anonymous=True, limits=SUBMIT_LIMIT)
def submit(ctx: Context, data: Submit) -> dict[str, Any]:
    """Send your answers to the version you were shown."""
    form, response, next_url = answers.submit(ctx, data.id, data.version, data.answers, return_url=data.return_url)
    out = {"id": response.id, "confirmation": form.confirmation, "submitted_at": response.submitted_at,
           "updated_at": response.updated_at}
    if response.payment_status:
        out["payment"] = {"status": response.payment_status, "next_url": next_url}
        asked = next((v for v in response.answers.values()
                      if isinstance(v, dict) and v.get("method") == "pay_for_me"), None)
        if asked is not None:
            out["payment"]["pay_for_me"] = {"slug": asked.get("request", ""), "url": asked.get("url", "")}
    return out


@dataclass
class PaymentOf:
    id: UUID  # the form
    response: UUID


@query("form.fill.payment", permission=GIVE, anonymous=True, limits=SUBMIT_LIMIT)
def payment(ctx: Context, data: PaymentOf) -> dict[str, Any]:
    """How the payment your answer asked for went: waiting, paid or failed."""
    return {"status": answers.payment_status(data.id, data.response)}


@dataclass
class Upload:
    id: UUID  # the form
    question: str
    name: str
    size: int  # in bytes
    content_type: str = ""


@command("form.fill.upload", permission=GIVE, anonymous=True, limits=SUBMIT_LIMIT)
def upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a file to answer a file question. Send its bytes to ``upload.url`` with ``upload.method``
    and ``upload.headers``; when ``upload.direct``, call form.fill.uploaded after. Then give the file's id as the
    question's answer."""
    file, target = answers.upload(ctx, data.id, data.question, data.name, data.content_type, data.size)
    return {"file": file, "upload": target}


@dataclass
class Uploaded:
    id: UUID  # the form
    file: UUID


@command("form.fill.uploaded", permission=GIVE, anonymous=True, limits=SUBMIT_LIMIT)
def uploaded(ctx: Context, data: Uploaded) -> dict[str, Any]:
    """Finish an upload whose bytes went straight to the storage provider."""
    return answers.uploaded(ctx, data.id, data.file)


OPERATIONS = [open_form, submit, payment, upload, uploaded]
