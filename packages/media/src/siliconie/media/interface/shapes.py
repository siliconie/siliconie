"""How the media library is shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context

from ..application import library
from ..application.ports import store
from ..domain import entities as e


def asset(ctx: Context, a: e.Asset, *, full: bool = False) -> dict[str, Any]:
    out = {"id": a.id, "name": a.name, "kind": a.kind, "content_type": a.content_type, "size": a.size,
           "alt": a.alt, "caption": a.caption, "credit": a.credit, "folder": a.folder_id, "tags": a.tags,
           "created_at": a.created_at}
    try:
        out["url"] = library.link(ctx, a)["url"]
    except Exception:  # noqa: BLE001 - its bytes are gone or not ready; show the record anyway
        out["url"] = None
    if full:
        who = identity.actors([a.uploaded_by]) if a.uploaded_by else {}
        out["uploaded_by"] = who[a.uploaded_by].display_name if a.uploaded_by in who else ""
        out["used_in"] = [{"kind": u.kind, "id": u.thing, "label": u.label} for u in store().uses.of(a.id)]
    return out


def folder(f: e.Folder) -> dict[str, Any]:
    return {"id": f.id, "name": f.name, "parent": f.parent_id}
