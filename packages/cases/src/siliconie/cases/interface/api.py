"""For other packages: the cases about a record, and moving them when a record becomes another.

    from siliconie.cases.interface import api as cases

    cases.of_subject("contact", contact_id)
    cases.move_subject("contact", merged, into)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..application.ports import store


def of_subject(subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """Number, title, priority and status of each case about the record, confidential ones included: show them only
    to those who may see them."""
    return [{"id": c.id, "container": c.container_id, "number": c.number, "title": c.title, "priority": c.priority,
             "status": c.status, "confidential": c.confidential}
            for c in store().cases.of_subject(subject_type, str(subject_id))]


def move_subject(subject_type: str, old: Any, new: Any) -> int:
    found = store().cases.of_subject(subject_type, str(old))
    for c in found:
        c.subject_id, c.updated_at = str(new), datetime.now(timezone.utc)
        store().cases.save(c)
    return len(found)
