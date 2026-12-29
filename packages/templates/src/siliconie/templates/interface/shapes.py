"""How templates are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.container.interface import api as containers

from ..application.ports import kind, store
from ..domain import entities as e


def brief(t: e.Template) -> dict[str, Any]:
    found = kind(t.kind)
    return {"id": t.id, "kind": t.kind, "kind_label": str(found.label) if found else t.kind, "name": t.name,
            "summary": t.summary, "tags": t.tags, "visibility": t.visibility, "status": t.status,
            "version": t.version, "uses": t.uses, "updated_at": t.updated_at,
            "hidden": t.hidden_at is not None, "hidden_reason": t.hidden_reason}


def template(t: e.Template, *, own: bool) -> dict[str, Any]:
    versions = store().versions.of(t.id)
    names = containers.names([t.container_id])
    out = {**brief(t), "description": t.description, "from_place": names.get(t.container_id, ""),
           "versions": [{"number": v.number, "notes": v.notes, "published_at": v.published_at} for v in versions],
           "content": versions[0].payload if versions else None}
    if own:
        out["draft"] = t.draft
        out["copied_from"] = t.copied_from
    return out


def made(m: e.Made) -> dict[str, Any]:
    t = store().templates.get(m.template_id)
    return {"id": m.id, "template": m.template_id, "template_name": t.name if t else "", "version": m.number,
            "thing": m.thing_id, "label": m.label, "at": m.at}
