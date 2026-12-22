"""For other packages, such as employment and hiring: positions and the roles they grant.

    from siliconie.positions.interface import api as positions

    positions.position(position_id)        # {"id", "container", "title", "status", "roles", "reports_to", ...}
    positions.in_place(position_id, place)
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e

OPEN, FROZEN, CLOSED = e.OPEN, e.FROZEN, e.CLOSED


def _id(value: Any) -> UUID | None:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (TypeError, ValueError):
        return None


def position(position_id: Any) -> dict[str, Any] | None:
    p = store().positions.get(_id(position_id)) if _id(position_id) else None
    if p is None:
        return None
    j = store().jobs.get(p.job_id)
    return {"id": p.id, "container": p.container_id, "title": p.title or (j.title if j else ""),
            "job": p.job_id, "job_title": j.title if j else "", "status": p.status, "roles": list(p.roles),
            "reports_to": p.reports_to_id, "headcount": p.headcount, "unit": p.unit_id,
            "pay_min": j.pay_min if j else None, "pay_max": j.pay_max if j else None,
            "currency": j.currency if j else ""}


def in_place(position_id: Any, place: UUID) -> bool:
    found = position(position_id)
    return found is not None and found["container"] == place


def reports_to(position_id: Any) -> UUID | None:
    found = position(position_id)
    return found["reports_to"] if found else None
