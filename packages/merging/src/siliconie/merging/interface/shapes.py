"""How a merge is shown."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.merging import Plan
from ..domain import trees


def _conflict(p: Plan, c: trees.Conflict) -> dict[str, Any]:
    def side(value: Any) -> Any:
        if c.part == trees.PLACE:
            return None if value is None else {"id": value, "title": p.titles.get(value, "")}
        return value

    return {"item": c.item, "type": p.types.get(c.item, ""), "title": p.titles.get(c.item, ""), "part": c.part,
            "old": side(c.old), "target": side(c.target), "source": side(c.source), "take": c.take,
            "clashes": [{"old": list(x.old), "target": list(x.target), "source": list(x.source)} for x in c.clashes],
            "because": [{"id": x, "title": p.titles.get(x, "")} for x in c.because]}


def plan(p: Plan) -> dict[str, Any]:
    return {"repository": p.repository["id"], "target": p.target, "source": p.source, "base": p.bases[0],
            "partial": p.partial, "also": sorted(p.also, key=str), "open": len(p.merged.open),
            "conflicts": [_conflict(p, c) for c in p.merged.conflicts],
            "items": [{"id": x, "type": p.types.get(x, ""), "title": _title(p, x), "how": how}
                      for x, how in p.merged.changed.items()]}


def _title(p: Plan, item: UUID) -> str:
    node = p.merged.tree.nodes.get(item)
    if node is None:
        return p.titles.get(item, "")
    made = p.says.blended.get(node.content)
    return made["title"] if made else p.named.get(node.content, "")


def item(p: Plan, key: UUID) -> dict[str, Any] | None:
    """What an item would say once merged."""
    node = p.merged.tree.nodes.get(key)
    if node is None:
        return None
    said = p.says[node.content]
    return {"id": key, "type": p.types.get(key, ""), "parent": node.parent, "title": said["title"],
            "body": said["body"], "fields": said["fields"]}
