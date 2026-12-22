"""For other packages: the cards about a record, and moving them when a record becomes another.

    from siliconie.pipelines.interface import api as pipelines

    pipelines.of_subject("contact", contact_id)
    pipelines.move_subject("contact", merged, into)
"""
from __future__ import annotations

from typing import Any

from ..application import cards
from ..application.ports import store


def of_subject(subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """Pipeline, stage, title, status and amount of each card about the record."""
    return [{"id": c.id, "container": c.container_id, "pipeline": c.pipeline_id, "stage": c.stage_id,
             "title": c.title, "status": c.status, "amount": c.amount}
            for c in store().cards.of_subject(subject_type, str(subject_id))]


def move_subject(subject_type: str, old: Any, new: Any) -> int:
    return cards.move_subject(subject_type, str(old), str(new))
