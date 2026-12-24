"""Telling a class's students and guardians with accounts, where notifications is installed, that marks are out."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("gradebook.published")
def published(ctx: Context, event: Any) -> None:
    a = store().assessments.get(event.assessment)
    if a is None:
        return
    subject = next((s for s in academics.subjects_of(a.class_id) if s["subject"] == a.subject_id), None)
    people: list[Any] = []
    for st in enrolment.in_class(a.class_id):
        people.extend(p for p in [st["person"], *(g["person"] for g in enrolment.guardians(st["id"]))] if p)
    if not people:
        return
    with system_context(event.container) as there:
        notifications.notify(there, list(dict.fromkeys(people)), "gradebook.published",
                             _("Marks for %(name)s in %(subject)s are out") % {
                                 "name": a.name, "subject": subject["name"] if subject else ""},
                             link="/gradebook/mine", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [published]
