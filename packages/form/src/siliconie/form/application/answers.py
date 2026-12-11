"""Answering a form, and reading what people answered."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, Unauthenticated, new_id

from ..domain import insights, questions
from ..domain.entities import MEMBERS, PAID, PAYMENT_FAILED, PUBLIC, SIGNED_IN, WAITING, Form, Response
from . import forms
from .events import ResponseDeleted, ResponsePaid, ResponseSubmitted
from .ports import collector, now, refusals, store


def _may_answer(ctx: Context, form: Form) -> None:
    """The form's audience decides who may answer; answering needs no role."""
    if form.audience == PUBLIC:
        return
    if ctx.actor.anonymous:
        raise Unauthenticated(code="sign_in_to_answer")
    if form.audience == SIGNED_IN:
        return
    if form.audience == MEMBERS:
        from siliconie.container.interface import api as containers

        if not containers.is_member(ctx.actor.id, form.container_id, through_ancestors=True):
            raise Forbidden(code="members_only")


def _respondent(ctx: Context) -> UUID | None:
    return None if ctx.actor.anonymous or ctx.actor.system else ctx.actor.id


def opening(ctx: Context, form_id: UUID) -> dict[str, Any]:
    """What a person sees when they open a form to answer it: its questions, whether it takes answers now, and
    their own earlier answer when they may change it."""
    form = forms.get(form_id)
    if not form.version:
        raise NotFound(code="form_not_published")
    _may_answer(ctx, form)
    version = forms.version(form)
    who = _respondent(ctx)
    earlier = store().responses.by(form.id, who) if who and form.one_per_person else None
    return {"form": form, "version": version, "taking": forms.taking(form, now()),
            "earlier": earlier if earlier and form.editable else None, "answered": earlier is not None,
            "payment_failed": earlier is not None and earlier.payment_status == PAYMENT_FAILED}


def submit(ctx: Context, form_id: UUID, version: int, given: Any, *, return_url: str = ""
           ) -> tuple[Form, Response, str]:
    """Keep one person's answers. ``version`` is the one they saw: when the form was published again meanwhile,
    nothing is kept and they reload it. A pay question's payment is asked for at once, for the form's place; the
    answer waits for it. Answers the form, the answer, and where a card payer pays (or nothing).

    A changed answer keeps a payment that was made or is awaited: it is never charged twice. An answer whose
    payment failed may always be given again, even on a form whose answers cannot be changed."""
    form = forms.get(form_id, lock=True)
    _may_answer(ctx, form)
    reason = forms.taking(form, now())
    if reason:
        raise Conflict(code=reason)
    if version != form.version:
        raise Conflict(code="form_changed")
    current = forms.version(form)
    asked = questions.questions_of(current.questions)
    pay = questions.pay_question(asked)
    who = _respondent(ctx)
    at = now()
    earlier = store().responses.by(form.id, who) if who and form.one_per_person else None
    if earlier is not None and not form.editable and earlier.payment_status != PAYMENT_FAILED:
        raise Conflict(code="already_answered")
    settled = earlier is not None and pay is not None and earlier.payment_status in (WAITING, PAID)
    checked = [q for q in asked if q.id != pay.id] if settled and pay is not None else asked
    with refusals():
        kept = questions.check_answers(checked, {k: v for k, v in given.items() if not settled or k != pay.id}
                                       if isinstance(given, dict) else given)
    to_pay = kept.pop(pay.id, None) if pay is not None else None
    if settled and earlier is not None and pay is not None and pay.id in earlier.answers:
        kept[pay.id] = earlier.answers[pay.id]  # a payment made or awaited stays as it is
    before = questions.files_in(_asked(form, earlier.version), earlier.answers) if earlier is not None else []
    _check_files(ctx, asked, kept, before)
    if earlier is not None:
        earlier.answers, earlier.version, earlier.updated_at = kept, form.version, at
        if earlier.payment_status not in (WAITING, PAID):
            earlier.payment_status, earlier.payment_id = "", None
        next_url = _collect(ctx, form, earlier, pay, to_pay, return_url)
        store().responses.save(earlier)
        response, changed = earlier, True
        now_held = questions.files_in(asked, kept)
        drop_files(ctx, [f for f in before if f not in now_held])
    else:
        response = Response(id=new_id(), form_id=form.id, version=form.version, respondent_id=who, answers=kept,
                            submitted_at=at, updated_at=at)
        next_url = _collect(ctx, form, response, pay, to_pay, return_url)
        store().responses.add(response)
        form.responses += 1
        store().forms.save(form)
        changed = False
    ctx.changed("answers", resource=response.id)
    ctx.emit(ResponseSubmitted(form=form.id, response=response.id, version=response.version, respondent=who,
                               changed=changed))
    return form, response, next_url


PAYMENT_STATES = {"succeeded": PAID, "failed": PAYMENT_FAILED}


def _collect(ctx: Context, form: Form, response: Response, pay: questions.Question | None,
             to_pay: dict[str, Any] | None, return_url: str) -> str:
    """Ask for a pay question's payment and keep how it went in the answer. Only the amount, currency and method
    are kept: the account and the payer's details go to payments."""
    if pay is None or to_pay is None:
        return ""
    take = collector()
    if take is None:
        raise Conflict("Payments are not available here.", code="payments_unavailable")
    if to_pay["method"] == questions.PAY_FOR_ME:
        _ask_others(ctx, take, form, response, pay, to_pay)
        return ""
    out = take.collect(ctx, response=response.id, amount=to_pay["amount"], currency=to_pay["currency"],
                       method=to_pay["method"], account=to_pay["account"], network=to_pay["network"],
                       payer=to_pay["payer"], return_url=return_url, description=form.title[:100])
    status = PAYMENT_STATES.get(str(out.get("status")), WAITING)
    response.payment_id, response.payment_status = UUID(str(out["payment"])), status
    response.answers[pay.id] = {"amount": to_pay["amount"], "currency": to_pay["currency"],
                                "method": to_pay["method"], "status": status}
    return str(out.get("next_url") or "") if status == WAITING else ""


def _ask_others(ctx: Context, take: Any, form: Form, response: Response, pay: questions.Question,
                to_pay: dict[str, Any]) -> None:
    """Others pay the answer's payment through a Pay For Me request the person answering shares. The answer keeps
    the request's address, so they can share it again."""
    if response.respondent_id is None:
        raise Conflict("Sign in to ask others to pay.", code="sign_in_to_ask_others")
    out = take.ask_others(ctx, response=response.id, amount=to_pay["amount"], currency=to_pay["currency"],
                          title=form.title[:120], message=to_pay.get("message") or "")
    response.payment_id, response.payment_status = UUID(str(out["request"])), WAITING
    response.answers[pay.id] = {"amount": to_pay["amount"], "currency": to_pay["currency"],
                                "method": questions.PAY_FOR_ME, "status": WAITING, "request": str(out["slug"]),
                                "url": str(out.get("url") or "")}


def payment_settled(ctx: Context, response_id: UUID, payment_id: UUID, paid: bool) -> Response | None:
    """A pay question's payment settled: the payment, or the Pay For Me request, the answer awaits (its id is
    kept as ``payment_id``). Only that one counts, once."""
    found = store().responses.find(response_id)
    if found is None or found.payment_id != payment_id or found.payment_status != WAITING:
        return None
    found.payment_status = PAID if paid else PAYMENT_FAILED
    form = forms.get(found.form_id)
    pay = questions.pay_question(_asked(form, found.version))
    if pay is not None and isinstance(found.answers.get(pay.id), dict):
        found.answers[pay.id] = {**found.answers[pay.id], "status": found.payment_status}
    store().responses.save(found)
    ctx.changed("payment", resource=found.id)
    ctx.emit(ResponsePaid(form=found.form_id, response=found.id, paid=paid))
    return found


def payment_status(form_id: UUID, response_id: UUID) -> str:
    """How an answer's payment went; anyone holding the form's and the answer's ids may ask."""
    form = forms.get(form_id)
    found = store().responses.get(form.id, response_id)
    if found is None:
        raise NotFound(code="response_not_found")
    return found.payment_status


def page(form_id: UUID, after: str | None, limit: int, version: int | None = None) -> list[Response]:
    form = forms.get(form_id)
    return store().responses.page(form.id, after, limit, version=version)


def delete(ctx: Context, form_id: UUID, response_id: UUID) -> None:
    form = forms.get(form_id, lock=True)
    found = store().responses.get(form.id, response_id)
    if found is None or not store().responses.delete(form.id, response_id):
        raise NotFound(code="response_not_found")
    drop_files(ctx, questions.files_in(_asked(form, found.version), found.answers))
    form.responses = max(0, form.responses - 1)
    store().forms.save(form)
    ctx.changed("answers", resource=response_id)
    ctx.emit(ResponseDeleted(form=form.id, response=response_id))


def _asked(form: Form, version: int | None) -> list[questions.Question]:
    return questions.questions_of(forms.version(form, version).questions)


def summary(form_id: UUID, *, version: int | None = None, bucket: str = "",
            tz_offset_minutes: int = 0) -> dict[str, Any]:
    form = forms.get(form_id)
    if not form.version:
        raise NotFound(code="form_not_published")
    rows = store().responses.all(form.id, version=version)
    return insights.summarise(_asked(form, version), rows, bucket=bucket, tz_offset_minutes=tz_offset_minutes)


def crosstab(form_id: UUID, rows_by: str, columns_by: str, version: int | None = None) -> dict[str, Any]:
    form = forms.get(form_id)
    with refusals():
        return insights.crosstab(_asked(form, version), store().responses.all(form.id, version=version), rows_by,
                                 columns_by)


def breakdown(form_id: UUID, group_by: str, measure: str, version: int | None = None) -> dict[str, Any]:
    form = forms.get(form_id)
    with refusals():
        return insights.breakdown(_asked(form, version), store().responses.all(form.id, version=version),
                                  group_by, measure)


def export(form_id: UUID, *, version: int | None = None, tz_offset_minutes: int = 0) -> dict[str, Any]:
    """Every answer as rows, the questions of ``version`` (the current one by default) as columns."""
    form = forms.get(form_id)
    if not form.version:
        raise NotFound(code="form_not_published")
    header, rows = insights.export_table(_asked(form, version), store().responses.all(form.id, version=version),
                                         tz_offset_minutes=tz_offset_minutes)
    return {"title": form.title, "header": header, "rows": list(rows)}


# Files ------------------------------------------------------------------------------------------------------------

FILE_PURPOSE = "form.answer"


def _file_question(form: Form, question_id: str) -> questions.Question:
    for q in _asked(form, None):
        if q.id == question_id and q.type == "file":
            return q
    raise Invalid(fields={"question": "not_a_file_question"})


def _answering(ctx: Context, form_id: UUID) -> Form:
    form = forms.get(form_id)
    if form.container_id != ctx.container.id:
        raise NotFound(code="form_not_found")
    _may_answer(ctx, form)
    reason = forms.taking(form, now())
    if reason:
        raise Conflict(code=reason)
    return form


def upload(ctx: Context, form_id: UUID, question_id: str, name: str, content_type: str,
           size: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start uploading a file to answer a file question. Answers the file and where to send its bytes; give the
    file's id as the question's answer once its bytes are there."""
    from siliconie.storage.interface import api as storage

    form = _answering(ctx, form_id)
    q = _file_question(form, question_id)
    kind = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if not questions.file_type_allowed(q.config, kind):
        raise Invalid(fields={"content_type": "type_not_allowed"})
    if q.config.get("max_mb") and size > int(q.config["max_mb"]) * 1024 * 1024:
        raise Invalid(fields={"size": "too_large"})
    return storage.start(ctx, name, kind, size, purpose=FILE_PURPOSE, person=_respondent(ctx))


def uploaded(ctx: Context, form_id: UUID, file_id: UUID) -> dict[str, Any]:
    """Finish an upload whose bytes went straight to the storage provider."""
    from siliconie.storage.interface import api as storage

    _answering(ctx, form_id)
    _own_file(ctx, str(file_id))
    return storage.finish(ctx, file_id)


def _own_file(ctx: Context, file_id: str, *, ready: bool = False) -> dict[str, Any]:
    """A file uploaded to answer a form here, by the person answering (or by nobody, for an anonymous answer)."""
    from siliconie.storage.interface import api as storage

    found = storage.file(ctx, UUID(file_id))
    if found is None or found["purpose"] != FILE_PURPOSE or found["created_by"] != _respondent(ctx) or \
            (ready and found["status"] != "ready"):
        raise NotFound(code="file_not_found")
    return found


def _check_files(ctx: Context, asked: list[questions.Question], kept: dict[str, Any],
                 earlier: list[str]) -> None:
    wrong = {}
    for q in asked:
        for fid in (kept.get(q.id) or []) if q.type == "file" else []:
            if fid in earlier:
                continue  # already part of this person's answer
            try:
                _own_file(ctx, fid, ready=True)
            except NotFound:
                wrong[f"answers.{q.id}"] = "answer_file_unknown"
    if wrong:
        raise Invalid(fields=wrong)


def drop_files(ctx: Context, file_ids: list[str]) -> None:
    """Delete files an answer no longer holds."""
    from siliconie.storage.interface import api as storage

    for fid in file_ids:
        try:
            storage.delete(ctx, UUID(fid))
        except NotFound:
            pass


def files_of(ctx: Context, response: Response) -> dict[str, dict[str, Any]]:
    """What the files of an answer are: their names, types and sizes, by id."""
    from siliconie.storage.interface import api as storage

    form = forms.get(response.form_id)
    out = {}
    for fid in questions.files_in(_asked(form, response.version), response.answers):
        found = storage.file(ctx, UUID(fid))
        if found is not None:
            out[fid] = {"name": found["name"], "content_type": found["content_type"], "size": found["size"]}
    return out


def file_link(ctx: Context, form_id: UUID, response_id: UUID, file_id: UUID, *, download: bool = False) -> dict:
    """A short-lived link to a file given in an answer, for those who read the answers."""
    from siliconie.storage.interface import api as storage

    form = forms.get(form_id)
    response = store().responses.get(form.id, response_id)
    if response is None:
        raise NotFound(code="response_not_found")
    if str(file_id) not in questions.files_in(_asked(form, response.version), response.answers):
        raise NotFound(code="file_not_found")
    return storage.link(ctx, file_id, download=download)
