"""Kinds of credentials. A place's reach every place inside it; the platform's reach everyone."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .ports import as_uuid, reach, store


def listed(ctx: Context, *, retired: bool = False) -> list[e.Kind]:
    """Those usable here, by title."""
    return [k for k in store().kinds.of(reach(ctx)) if retired or not k.retired]


def get(ctx: Context, kind_id: Any) -> e.Kind:
    found = store().kinds.get(as_uuid(kind_id, "no_such_credential_kind"))
    if found is None or found.container_id not in reach(ctx):
        raise Refused("no_such_credential_kind")
    return found


def create(ctx: Context, given: dict[str, Any]) -> e.Kind:
    kind = e.Kind(id=new_id(), container_id=ctx.container.id, title="")
    _details(kind, {"title": "", **given})
    store().kinds.add(kind)
    return kind


def change(ctx: Context, kind_id: Any, given: dict[str, Any]) -> e.Kind:
    """Records kept before stay as they are. Reminders already planned stay too."""
    kind = get(ctx, kind_id)
    if kind.container_id != ctx.container.id:
        raise Refused("credential_kind_kept_above")
    _details(kind, given)
    store().kinds.save(kind)
    return kind


def _details(kind: e.Kind, given: dict[str, Any]) -> None:
    if "title" in given:
        kind.title = rules.text(given["title"], "title", 200, required=True)
    if "about" in given:
        kind.about = rules.about(given["about"])
    if "guide" in given:
        kind.guide = rules.text(given["guide"], "guide", 2000)
    if "remind_days" in given:
        kind.remind_days = rules.remind_days(given["remind_days"])
    for name in ("needs_expiry", "needs_number", "needs_file", "retired"):
        if name in given:
            setattr(kind, name, bool(given[name]))
