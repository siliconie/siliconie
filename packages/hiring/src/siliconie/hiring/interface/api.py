"""For other packages: someone's applications, and who was hired for an opening.

    from siliconie.hiring.interface import api as hiring

    hiring.applications_of(person)   # stage and status of each application they made, everywhere
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import applications as apps


def applications_of(person: UUID) -> list[dict[str, Any]]:
    return [{"id": a.id, "place": a.container_id, "opening": a.opening_id, "stage": a.stage, "status": a.status}
            for a in apps.mine(person)]
