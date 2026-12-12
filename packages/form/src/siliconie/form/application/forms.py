"""Making and running forms: create, edit the draft, change how answers are taken, publish, close, archive."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id

from ..domain import questions, rules
from ..domain.entities import Form, Version
from ..domain.errors import Blocked, Rejected
from .events import FormArchived, FormClosed, FormCreated, FormPublished
from .ports import collector, now, refusals, store

RESOURCE = "form.form"


def get(form_id: UUID, *, lock: bool = False) -> Form:
    found = store().forms.get(form_id, lock=lock)
    if found is None:
        raise NotFound(code="form_not_found")
    return found


def create(ctx: Context, *, title: str, description: str = "", copy_of: Form | None = None) -> Form:
    """A new draft form here. Its maker owns it."""
    from siliconie.authority.interface import api as authority

    with refusals():
        title = rules.check_title(title)
        description = rules.check_text(description, "description", rules.DESCRIPTION_LENGTH)
    at = now()
    form = Form(id=new_id(), container_id=ctx.container.id, title=title, description=description,
                created_by=None if ctx.actor.system else ctx.actor.id, created_at=at, updated_at=at)
    if copy_of is not None:
        form = replace(copy_of, id=form.id, container_id=form.container_id, title=title, description=description,
                       status="draft", revision=0, version=0, responses=0, created_by=form.created_by,
                       created_at=at, updated_at=at, published_at=None)
    store().forms.add(form)
    authority.claim(ctx, RESOURCE, form.id)
    ctx.changed("title", resource=form.id)
    ctx.emit(FormCreated(form=form.id, creator=form.created_by))
    return form


SETTINGS = ("title", "description", "audience", "one_per_person", "editable", "closes_at", "max_responses",
            "confirmation")


def update(ctx: Context, form_id: UUID, changes: dict[str, Any]) -> Form:
    """Change the title, the description, or how answers are taken. Takes effect at once, even when published."""
    form = get(form_id, lock=True)
    with refusals():
        rules.editable(form)
        if "title" in changes:
            form.title = rules.check_title(changes["title"])
        if "description" in changes:
            form.description = rules.check_text(changes["description"], "description", rules.DESCRIPTION_LENGTH)
        if "confirmation" in changes:
            form.confirmation = rules.check_text(changes["confirmation"], "confirmation",
                                                 rules.CONFIRMATION_LENGTH)
        for key in ("audience", "one_per_person", "editable", "closes_at", "max_responses"):
            if key in changes:
                setattr(form, key, changes[key])
        rules.check_settings(form)
    form.updated_at = now()
    store().forms.save(form)
    ctx.changed(*[k for k in changes if k in SETTINGS], resource=form.id)
    return form


def save_draft(ctx: Context, form_id: UUID, revision: int, sections: Any, items: Any) -> Form:
    """Replace the draft's sections and questions. ``revision`` is the one the editor started from: when someone
    saved meanwhile, nothing is saved and the editor reloads."""
    form = get(form_id, lock=True)
    with refusals():
        rules.editable(form)
        if revision != form.revision:
            raise Blocked("stale_revision", "Someone saved this form meanwhile. Reload it and try again.")
        form.sections, form.questions = questions.clean_draft(sections, items)
    form.revision += 1
    form.updated_at = now()
    store().forms.save(form)
    ctx.changed("questions", resource=form.id)
    return form


def publish(ctx: Context, form_id: UUID) -> Form:
    """Start taking answers. When the questions changed since the last version, they become a new version;
    answers already given keep the version they answered."""
    form = get(form_id, lock=True)
    with refusals():
        status = rules.move(form, "publish")
        questions.check_publishable(form.questions)
        rules.check_settings(form)
        pay = questions.pay_question(questions.questions_of(form.questions))
        if pay is not None:
            taker = collector()
            if taker is None:
                raise Rejected(f"questions.{pay.id}", "pay_unavailable")
            if set(pay.config.get("methods") or []) - taker.methods(ctx):
                raise Rejected(f"questions.{pay.id}", "pay_method_unavailable")
    current = store().versions.get(form.id, form.version) if form.version else None
    fresh = current is None or not rules.same_questions(current.sections, current.questions, form.sections,
                                                        form.questions)
    at = now()
    if fresh:
        form.version += 1
        store().versions.add(Version(id=new_id(), form_id=form.id, number=form.version, sections=form.sections,
                                     questions=form.questions, published_by=_person(ctx), published_at=at))
    form.status, form.published_at, form.updated_at = status, at, at
    store().forms.save(form)
    ctx.changed("status", "version", resource=form.id)
    ctx.emit(FormPublished(form=form.id, version=form.version, new_version=fresh))
    return form


def close(ctx: Context, form_id: UUID) -> Form:
    return _move(ctx, form_id, "close", FormClosed)


def archive(ctx: Context, form_id: UUID) -> Form:
    return _move(ctx, form_id, "archive", FormArchived)


def _move(ctx: Context, form_id: UUID, action: str, event: Any) -> Form:
    form = get(form_id, lock=True)
    with refusals():
        form.status = rules.move(form, action)
    form.updated_at = now()
    store().forms.save(form)
    ctx.changed("status", resource=form.id)
    ctx.emit(event(form=form.id))
    return form


def duplicate(ctx: Context, form_id: UUID, title: str = "") -> Form:
    """A new draft with the same questions and settings, owned by whoever copied it. Answers stay behind."""
    source = get(form_id)
    return create(ctx, title=title or source.title, description=source.description, copy_of=source)


def page(ctx: Context, permission: str, after: str | None, limit: int, *, status: str = "",
         text: str = "") -> list[Form]:
    return store().forms.page(ctx, permission, after, limit, status=status, text=text.strip())


def versions(form_id: UUID) -> list[dict[str, Any]]:
    form = get(form_id)
    counts = store().responses.counts(form.id)
    return [{"number": v.number, "published_at": v.published_at, "published_by": v.published_by,
             "questions": len(v.questions), "responses": counts.get(v.number, 0), "current": v.number == form.version}
            for v in store().versions.of(form.id)]


def version(form: Form, number: int | None = None) -> Version:
    """A published version: the one answered now, unless another is named."""
    number = number or form.version
    found = store().versions.get(form.id, number) if number else None
    if found is None:
        raise NotFound(code="version_not_found")
    return found


def _person(ctx: Context) -> UUID | None:
    return None if ctx.actor.system or ctx.actor.anonymous else ctx.actor.id


def taking(form: Form, at: datetime) -> str | None:
    return rules.taking_answers(form, at)

