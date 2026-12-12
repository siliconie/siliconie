"""Build requests as a thread's subject: the person who asked to build a template and the platform's staff who
review builds talk in the request's thread. Each step of the review (asked, sent back, sent again, approved,
rejected, withdrawn) is posted in it as a note, and what the person who took it wrote as their message."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, allowed, on, plugin

from siliconie.container.interface import api as containers

from ..application import messages, threads
from ..application.ports import Subject, as_uuid

TYPE = "container.build"
REVIEW = "container.build.approve"
LINK = "/builds"


def _build(subject_id: Any) -> containers.BuildSummary | None:
    try:
        return containers.build_of(as_uuid(subject_id))
    except ValueError:
        return None


def _place(found: containers.BuildSummary) -> UUID | None:
    if found.parent is not None:
        return found.parent
    root = containers.root()
    return root.id if root is not None else None


def _staff(ctx: Any) -> bool:
    return bool(ctx.actor.system) or allowed(ctx, REVIEW)


@plugin("container_build", default=True)
class BuildRequests(Subject):
    type = TYPE

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _build(subject_id)
        return None if found is None else _place(found)

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        found = _build(subject_id)
        return found is not None and (found.person == ctx.actor.id or _staff(ctx))

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        return _staff(ctx)

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        found = _build(subject_id)
        return [] if found is None else [found.person]

    def title(self, ctx: Any, subject_id: str) -> str:
        found = _build(subject_id)
        return "" if found is None else found.template_name

    def link(self, ctx: Any, subject_id: str) -> str:
        return LINK


def _step(action: str) -> str:
    return {
        "submitted": _("Asked to build it."),
        "returned": _("Sent back for changes."),
        "resubmitted": _("Sent again."),
        "approved": _("Approved."),
        "rejected": _("Rejected."),
        "withdrawn": _("Called off."),
    }.get(action, action)


@on("container.build.reviewed")
def reviewed(ctx: Context, event: Any) -> None:
    """Post the step in the request's thread, and what its taker wrote as their own message."""
    thread = threads.subject_thread(TYPE, event.build) or threads.open_subject(ctx, TYPE, event.build)
    if event.note and event.by is not None:
        messages.post_said(ctx, thread, event.by, event.note)
    messages.post_note(ctx, thread, event.action, _step(event.action), {"status": event.status})


LISTENERS = [reviewed]
