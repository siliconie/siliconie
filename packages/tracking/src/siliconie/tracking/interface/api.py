"""What other packages may use of tracking. The package that owns a trackable thing records its milestones and
reads its history and position here; people follow it and report positions through tracking's own operations,
as the thing's ``tracking.subject`` plug-in allows.

    from siliconie.tracking.interface import api as tracking

    tracking.record(ctx, "logistics.shipment", shipment.id, "picked_up", note="At the shop", lat=-6.8, lng=39.2)
    tracking.history("logistics.shipment", str(shipment.id))   # [{"code", "at", "note", "by", "lat", "lng"}]
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from siliconie.kernel import Context

from ..application import following
from ..application.ports import SUBJECT, Subject  # noqa: F401  for packages that plug in a subject
from . import shapes


def record(ctx: Context, subject_type: str, subject_id: Any, code: str, *, note: str = "", lat: Any = None,
           lng: Any = None, at: datetime | None = None) -> dict[str, Any]:
    """Keep that a thing reached a step (``code``: lower-case letters, digits and underscores)."""
    return shapes.milestone(following.record(ctx, subject_type, subject_id, code, note=note, lat=lat, lng=lng,
                                             at=at))


def report(ctx: Context, subject_type: str, subject_id: Any, lat: Any, lng: Any,
           accuracy_m: Any = None) -> dict[str, Any] | None:
    """Say where a moving thing is, as ``tracking.position.report`` would, for a package that reports for many
    things at once. Raises ``NotFound`` when the caller may not, ``Conflict`` when it is not moving now."""
    return shapes.position(following.report(ctx, subject_type, subject_id, lat, lng, accuracy_m))


def history(subject_type: str, subject_id: Any, *, full: bool = True) -> list[dict[str, Any]]:
    """Its milestones, oldest first. ``full=False`` leaves out notes, who and where: for anyone to see."""
    return [shapes.milestone(x, full=full) for x in following.history(subject_type, str(subject_id))]


def position(subject_type: str, subject_id: Any) -> dict[str, Any] | None:
    """Where it was last said to be: ``{"lat", "lng", "accuracy_m", "at"}``, or None."""
    return shapes.position(following.latest(subject_type, str(subject_id)))
