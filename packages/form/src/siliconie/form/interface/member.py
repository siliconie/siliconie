"""Operations for the people who make forms and read their answers (the ``member`` audience). What each may do
comes from their role here and from their relation to the form: its maker owns it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Page, ResourceRef, can, command, page_of, query

from ..application import answers, forms
from ..domain.entities import STATUSES
from ..domain.insights import BUCKETS
from . import shapes

MEMBER = ["member"]
RESOURCE = forms.RESOURCE
CREATE, LIST, READ, MANAGE = "form.form.create", "form.form.list", "form.form.read", "form.form.manage"
ANSWERS_READ, ANSWERS_MANAGE = "form.response.read", "form.response.manage"
PERMISSIONS = [CREATE, LIST, READ, MANAGE, ANSWERS_READ, ANSWERS_MANAGE]

ACTIONS = {"manage": MANAGE, "answers": ANSWERS_READ, "delete_answers": ANSWERS_MANAGE}


def _shown(ctx: Context, form) -> dict[str, Any]:
    return shapes.form(form, can(ctx, ACTIONS, ResourceRef(RESOURCE, form.id)))


@dataclass
class NewForm:
    title: str
    description: str = ""


@command("form.form.create", permission=CREATE, audiences=MEMBER)
def create(ctx: Context, data: NewForm) -> dict[str, Any]:
    """Start a new form here, as a draft. You own it."""
    return _shown(ctx, forms.create(ctx, title=data.title, description=data.description))


@dataclass
class Listing(Page):
    status: str = ""
    text: str = ""


@query("form.form.list", permission=LIST, audiences=MEMBER)
def listing(ctx: Context, data: Listing) -> dict[str, Any]:
    """The forms here you may see, newest first. Archived forms show only when asked for."""
    if data.status and data.status not in STATUSES:
        raise Invalid(fields={"status": "unknown_status"})
    return page_of(ctx, lambda after, limit: forms.page(ctx, READ, after, limit, status=data.status,
                                                         text=data.text), data, shapes.brief)


@dataclass
class One:
    id: UUID


@query("form.form.show", permission=READ, resource=RESOURCE, audiences=MEMBER)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A form with its draft and settings, and what you may do with it."""
    return _shown(ctx, forms.get(data.id))


@dataclass
class Settings:
    id: UUID
    title: str | None = None
    description: str | None = None
    audience: str | None = None
    one_per_person: bool | None = None
    editable: bool | None = None
    closes_at: datetime | None = None
    max_responses: int | None = None
    confirmation: str | None = None
    clear: list[str] = field(default_factory=list)  # settings to empty: closes_at, max_responses


CLEARABLE = ("closes_at", "max_responses")


@command("form.form.update", permission=MANAGE, resource=RESOURCE, audiences=MEMBER)
def update(ctx: Context, data: Settings) -> dict[str, Any]:
    """Change the title, description or how answers are taken. Takes effect at once."""
    bad = [c for c in data.clear if c not in CLEARABLE]
    if bad:
        raise Invalid(fields={"clear": "not_clearable"})
    changes = {k: getattr(data, k) for k in forms.SETTINGS if getattr(data, k) is not None}
    changes.update({k: None for k in data.clear})
    return _shown(ctx, forms.update(ctx, data.id, changes))


@dataclass
class Draft:
    id: UUID
    revision: int
    sections: list[Any] = field(default_factory=list)
    questions: list[Any] = field(default_factory=list)


@command("form.form.save", permission=MANAGE, resource=RESOURCE, audiences=MEMBER)
def save(ctx: Context, data: Draft) -> dict[str, Any]:
    """Replace the draft's sections and questions. Name the revision you started from."""
    return _shown(ctx, forms.save_draft(ctx, data.id, data.revision, data.sections, data.questions))


@command("form.form.publish", permission=MANAGE, resource=RESOURCE, audiences=MEMBER)
def publish(ctx: Context, data: One) -> dict[str, Any]:
    """Start (or go on) taking answers to the draft as it is now."""
    return _shown(ctx, forms.publish(ctx, data.id))


@command("form.form.close", permission=MANAGE, resource=RESOURCE, audiences=MEMBER)
def close(ctx: Context, data: One) -> dict[str, Any]:
    """Stop taking answers. Publishing again opens it."""
    return _shown(ctx, forms.close(ctx, data.id))


@command("form.form.archive", permission=MANAGE, resource=RESOURCE, audiences=MEMBER)
def archive(ctx: Context, data: One) -> dict[str, Any]:
    """Put a form away for good. Its answers stay readable."""
    return _shown(ctx, forms.archive(ctx, data.id))


@dataclass
class Copy:
    id: UUID
    title: str = ""


@command("form.form.duplicate", permission=READ, resource=RESOURCE, audiences=MEMBER)
def duplicate(ctx: Context, data: Copy) -> dict[str, Any]:
    """A new draft with this form's questions and settings, owned by you. Needs the right to make forms too."""
    from siliconie.kernel import authorize

    authorize(ctx, CREATE)
    return _shown(ctx, forms.duplicate(ctx, data.id, data.title))


@query("form.form.versions", permission=READ, resource=RESOURCE, audiences=MEMBER)
def versions(ctx: Context, data: One) -> dict[str, Any]:
    """Every version the form was published as, newest first, with how many answered each."""
    return {"items": forms.versions(data.id)}


@dataclass
class Answers:
    id: UUID
    version: int | None = None
    cursor: str = ""
    limit: int = 50


@query("form.response.list", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def responses(ctx: Context, data: Answers) -> dict[str, Any]:
    """The answers given to a form, newest first."""
    page = Page(cursor=data.cursor, limit=data.limit)
    return page_of(ctx, lambda after, limit: answers.page(data.id, after, limit, data.version), page,
                   lambda r: {**shapes.response(r), "files": answers.files_of(ctx, r)})


@dataclass
class OneAnswer:
    id: UUID
    response: UUID


@command("form.response.delete", permission=ANSWERS_MANAGE, resource=RESOURCE, audiences=MEMBER)
def delete_response(ctx: Context, data: OneAnswer) -> dict[str, Any]:
    """Remove one answer for good."""
    answers.delete(ctx, data.id, data.response)
    return {"deleted": True}


@dataclass
class AnswerFile:
    id: UUID
    response: UUID
    file: UUID
    download: bool = False  # save it rather than open it in the browser


@query("form.response.file", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def response_file(ctx: Context, data: AnswerFile) -> dict[str, Any]:
    """A link to a file given in an answer, working for a few minutes."""
    return answers.file_link(ctx, data.id, data.response, data.file, download=data.download)


@dataclass
class Insight:
    id: UUID
    version: int | None = None
    bucket: str = ""
    tz_offset_minutes: int = 0


def _tz(minutes: int) -> None:
    if not -14 * 60 <= minutes <= 14 * 60:
        raise Invalid(fields={"tz_offset_minutes": "out_of_range"})


@query("form.insights", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def insights(ctx: Context, data: Insight) -> dict[str, Any]:
    """What the answers say: totals, a trend over time, when people answer, and each question's figures."""
    if data.bucket and data.bucket not in BUCKETS:
        raise Invalid(fields={"bucket": "unknown_bucket"})
    _tz(data.tz_offset_minutes)
    return answers.summary(data.id, version=data.version, bucket=data.bucket,
                           tz_offset_minutes=data.tz_offset_minutes)


@dataclass
class Crosstab:
    id: UUID
    rows: str
    columns: str
    version: int | None = None


@query("form.crosstab", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def crosstab(ctx: Context, data: Crosstab) -> dict[str, Any]:
    """How the answers to one choice question split by the answers to another."""
    return answers.crosstab(data.id, data.rows, data.columns, data.version)


@dataclass
class Breakdown:
    id: UUID
    group_by: str
    measure: str
    version: int | None = None


@query("form.breakdown", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def breakdown(ctx: Context, data: Breakdown) -> dict[str, Any]:
    """A number question's figures for each answer to a choice question."""
    return answers.breakdown(data.id, data.group_by, data.measure, data.version)


@dataclass
class Export:
    id: UUID
    version: int | None = None
    tz_offset_minutes: int = 0


@query("form.export", permission=ANSWERS_READ, resource=RESOURCE, audiences=MEMBER)
def export(ctx: Context, data: Export) -> dict[str, Any]:
    """Every answer as a table, for a spreadsheet: a header row, then a row per answer."""
    _tz(data.tz_offset_minutes)
    return answers.export(data.id, version=data.version, tz_offset_minutes=data.tz_offset_minutes)


OPERATIONS = [create, listing, show, update, save, publish, close, archive, duplicate, versions, responses,
              delete_response, response_file, insights, crosstab, breakdown, export]
