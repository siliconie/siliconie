"""How badges and progress are shown in answers."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context

from ..application import earning
from ..application.ports import store
from ..domain import entities as e


def badge(b: e.Badge) -> dict[str, Any]:
    return {"id": b.id, "code": b.code, "name": b.name, "description": b.description, "icon": b.icon,
            "rule": b.rule, "value": b.value, "reason": b.reason, "active": b.active,
            "earned_by": store().earned.count(b.id)}


def person(ctx: Context, who: UUID) -> dict[str, Any]:
    p = earning.progress(ctx.container.id, who)
    levels = sorted(ctx.settings("achievements.levels"))
    out = earning.shown(p)
    if p is not None:
        out["streak"] = earning.streak_now(ctx, p)
    level = out["level"]
    out["next_level_xp"] = levels[level] if level < len(levels) else None
    badges = {b.id: b for b in store().badges.of(ctx.container.id)}
    out["badges"] = [{"code": badges[x.badge_id].code, "name": badges[x.badge_id].name,
                      "icon": badges[x.badge_id].icon, "at": x.at, "note": x.note}
                     for x in store().earned.of(ctx.container.id, who) if x.badge_id in badges]
    out["recent"] = [{"xp": a.xp, "reason": a.reason, "at": a.at}
                     for a in store().awards.of(ctx.container.id, who, 20)]
    return out


def board(ctx: Context, limit: int) -> list[dict[str, Any]]:
    top = store().progress.top(ctx.container.id, limit)
    names = identity.actors([p.person_id for p in top])
    return [{"place": i + 1, "person": p.person_id,
             "name": names[p.person_id].display_name if p.person_id in names else "", "xp": p.xp, "level": p.level}
            for i, p in enumerate(top)]
