"""How links are shown."""
from __future__ import annotations

from typing import Any

from ..application.ports import Kind, kinds
from ..domain import entities as e


def kind(k: Kind) -> dict[str, Any]:
    return {"kind": k.kind, "label": str(k.label or k.kind), "inverse": str(k.inverse or k.label or k.kind),
            "symmetric": k.symmetric, "acyclic": k.acyclic, "same_type": k.same_type,
            "from_types": list(k.from_types), "to_types": list(k.to_types)}


def link(x: e.Link, told: dict[tuple[str, str], dict[str, Any]] | None = None) -> dict[str, Any]:
    told = told or {}
    k = kinds().get(x.kind)
    return {"id": x.id, "kind": x.kind, "label": str(k.label) if k else x.kind,
            "inverse": str(k.inverse or k.label) if k else x.kind, "place": x.container_id,
            "from": {"type": x.from_type, "id": x.from_id, **told.get(x.source.key, {})},
            "to": {"type": x.to_type, "id": x.to_id, **told.get(x.target.key, {})},
            "status": x.status, "note": x.note, "created_by": x.created_by, "created_at": x.created_at,
            "decided_by": x.decided_by, "decided_at": x.decided_at}
