"""For other packages: what is planned or was done about a record, and moving it when a record becomes another.

    from siliconie.activities.interface import api as activities

    activities.of_subject("contact", contact_id)          # newest last
    activities.move_subject("contact", merged, into)
"""
from __future__ import annotations

from typing import Any

from ..application import activities
from ..application.ports import store


def of_subject(subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """Kind, title, status, due and done times of each activity about the record."""
    return [{"id": a.id, "container": a.container_id, "kind": a.kind, "title": a.title, "status": a.status,
             "due_at": a.due_at, "done_at": a.done_at, "owner": a.owner_id}
            for a in store().activities.of_subject(subject_type, str(subject_id))]


def move_subject(subject_type: str, old: Any, new: Any) -> int:
    return activities.move_subject(subject_type, str(old), str(new))
