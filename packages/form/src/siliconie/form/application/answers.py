"""Answering a form, and reading what people answered."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, NotFound, Unauthenticated, new_id

from ..domain import insights, questions
from ..domain.entities import MEMBERS, PUBLIC, SIGNED_IN, Form, Response
from . import forms
from .events import ResponseDeleted, ResponseSubmitted
from .ports import now, refusals, store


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
            "earlier": earlier if earlier and form.editable else None, "answered": earlier is not None}


def submit(ctx: Context, form_id: UUID, version: int, given: Any) -> tuple[Form, Response]:
    """Keep one person's answers. ``version`` is the one they saw: when the form was published again meanwhile,
    nothing is kept and they reload it."""
    form = forms.get(form_id, lock=True)
    _may_answer(ctx, form)
    reason = forms.taking(form, now())
    if reason:
        raise Conflict(code=reason)
    if version != form.version:
        raise Conflict(code="form_changed")
    current = forms.version(form)
    with refusals():
        kept = questions.check_answers(questions.questions_of(current.questions), given)
    who = _respondent(ctx)
    at = now()
    earlier = store().responses.by(form.id, who) if who and form.one_per_person else None
    if earlier is not None:
        if not form.editable:
            raise Conflict(code="already_answered")
        earlier.answers, earlier.version, earlier.updated_at = kept, form.version, at
        store().responses.save(earlier)
        response, changed = earlier, True
    else:
        response = Response(id=new_id(), form_id=form.id, version=form.version, respondent_id=who, answers=kept,
                            submitted_at=at, updated_at=at)
        store().responses.add(response)
        form.responses += 1
        store().forms.save(form)
        changed = False
    ctx.changed("answers", resource=response.id)
    ctx.emit(ResponseSubmitted(form=form.id, response=response.id, version=response.version, respondent=who,
                               changed=changed))
    return form, response


def page(form_id: UUID, after: str | None, limit: int, version: int | None = None) -> list[Response]:
    form = forms.get(form_id)
    return store().responses.page(form.id, after, limit, version=version)


def delete(ctx: Context, form_id: UUID, response_id: UUID) -> None:
    form = forms.get(form_id, lock=True)
    if not store().responses.delete(form.id, response_id):
        raise NotFound(code="response_not_found")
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
