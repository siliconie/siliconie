"""What engagement's operations answer."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application import stickers as sticker_use
from ..domain import entities as e


def people(ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    found = identity.actors([i for i in ids if i is not None])
    return {i: {"id": a.id, "name": a.display_name, "handle": a.handle} for i, a in found.items()}


def _person(who: dict[UUID, dict[str, Any]], pid: UUID) -> dict[str, Any]:
    return who.get(pid) or {"id": pid, "name": "", "handle": None}


def page(items: list[Any], limit: int) -> dict[str, Any]:
    """A page, newest first: ``next`` is the ``before`` that fetches the next one."""
    return {"items": items, "next": str(items[-1]["id"]) if len(items) >= limit and items else None}


def _target(x: Any) -> dict[str, Any]:
    return {"target_type": x.target_type, "target_id": x.target_id}


def reactions(rows: list[e.Reaction]) -> list[dict[str, Any]]:
    who = people([r.person_id for r in rows])
    return [{"id": r.id, **_target(r), "person": _person(who, r.person_id), "kind": r.kind, "value": r.value,
             "key": f"{r.kind}:{r.value}", "created_at": r.created_at} for r in rows]


def rating(r: e.Rating, who: dict[UUID, dict[str, Any]] | None = None) -> dict[str, Any]:
    who = who if who is not None else people([r.person_id])
    return {"id": r.id, **_target(r), "person": _person(who, r.person_id), "value": r.value, "review": r.review,
            "criteria": r.criteria, "reply": r.reply, "replied_at": r.replied_at, "hidden": r.hidden,
            "hidden_reason": r.hidden_reason, "created_at": r.created_at, "updated_at": r.updated_at}


def ratings(rows: list[e.Rating]) -> list[dict[str, Any]]:
    who = people([r.person_id for r in rows])
    return [rating(r, who) for r in rows]


def bookmark(b: e.Bookmark) -> dict[str, Any]:
    return {"id": b.id, **_target(b), "collection": b.collection, "created_at": b.created_at}


def follow(f: e.Follow) -> dict[str, Any]:
    return {"id": f.id, **_target(f), "created_at": f.created_at}


def share(s: e.Share) -> dict[str, Any]:
    return {"id": s.id, **_target(s), "destination_type": s.destination_type, "destination_id": s.destination_id,
            "note": s.note, "created_at": s.created_at}


def mentions(rows: list[e.Mention]) -> list[dict[str, Any]]:
    who = people([r.person_id for r in rows])
    return [{"id": r.id, **_target(r), "by": _person(who, r.person_id), "created_at": r.created_at} for r in rows]


def activity(kind: str, rows: list[Any]) -> list[dict[str, Any]]:
    if kind == "reactions":
        return reactions(rows)
    if kind == "ratings":
        return ratings(rows)
    if kind == "bookmarks":
        return [bookmark(b) for b in rows]
    if kind == "follows":
        return [follow(f) for f in rows]
    return mentions(rows)


def report(r: e.Report, *, moderator: bool = False) -> dict[str, Any]:
    out = {"id": r.id, **_target(r), "place": r.container_id, "reason": r.reason, "details": r.details,
           "status": r.status, "note": r.note, "decided_at": r.decided_at, "created_at": r.created_at}
    if moderator:
        who = people([r.reporter_id] + ([r.decided_by] if r.decided_by else []))
        out["reporter"] = _person(who, r.reporter_id)
        out["decided_by"] = _person(who, r.decided_by) if r.decided_by else None
    return out


def reports(rows: list[e.Report], *, moderator: bool = False) -> list[dict[str, Any]]:
    return [report(r, moderator=moderator) for r in rows]


def pack(p: e.StickerPack, items: list[e.Sticker], links: dict[UUID, str]) -> dict[str, Any]:
    return {"id": p.id, "place": p.container_id, "code": p.code, "name": p.name, "status": p.status,
            "position": p.position, "stickers": [sticker(s, links) for s in items]}


def sticker(s: e.Sticker, links: dict[UUID, str]) -> dict[str, Any]:
    return {"id": s.id, "pack": s.pack_id, "name": s.name, "emoji": s.emoji, "file": s.file_id,
            "url": links.get(s.id), "position": s.position}


def packs(found: list[tuple[e.StickerPack, list[e.Sticker]]]) -> list[dict[str, Any]]:
    links = sticker_use.links([s for _, items in found for s in items])
    return [pack(p, items, links) for p, items in found]
