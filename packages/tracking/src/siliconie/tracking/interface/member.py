"""Tracking for people (``member``): following something they may follow, and saying where something they carry
is. The thing's own package decides who may do which."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import following
from . import shapes

MEMBER = ["member"]
FOLLOW = "tracking.follow"
REPORT = "tracking.report"
PERMISSIONS = [FOLLOW, REPORT]


@dataclass
class Subject:
    subject_type: str
    subject_id: str


@query("tracking.milestone.list", permission=FOLLOW, audiences=MEMBER)
def milestone_list(ctx: Context, data: Subject) -> list[dict[str, Any]]:
    """The steps something you follow has reached, oldest first."""
    sid = following.following(ctx, data.subject_type, data.subject_id)
    return [shapes.milestone(x) for x in following.history(data.subject_type, sid)]


@dataclass
class Trail(Subject):
    limit: int = 100


@query("tracking.position.show", permission=FOLLOW, audiences=MEMBER)
def position_show(ctx: Context, data: Trail) -> dict[str, Any]:
    """Where something you follow is now, and the way it came (newest ``limit`` positions, oldest first)."""
    sid = following.following(ctx, data.subject_type, data.subject_id)
    return {"latest": shapes.position(following.latest(data.subject_type, sid)),
            "trail": [shapes.position(p) for p in following.trail(data.subject_type, sid, data.limit)]}


@dataclass
class Report(Subject):
    lat: float
    lng: float
    accuracy_m: float | None = None


@command("tracking.position.report", permission=REPORT, audiences=MEMBER)
def position_report(ctx: Context, data: Report) -> dict[str, Any]:
    """Say where something you carry is now. Send it every few seconds while it moves."""
    return shapes.position(following.report(ctx, data.subject_type, data.subject_id, data.lat, data.lng,
                                            data.accuracy_m))


OPERATIONS = [milestone_list, position_show, position_report]
