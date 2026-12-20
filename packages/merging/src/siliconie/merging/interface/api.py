"""What other packages may use of merging, after checking who may. Errors are the kernel's.

    from siliconie.merging.interface import api as merging

    found = merging.preview(ctx, repo_id, branch_id)                 # into the main branch
    made = merging.merge(ctx, repo_id, branch_id, source_seen=found["source"]["head"],
                         target_seen=found["target"]["head"], settled=[...])

``items`` takes only the source's changes to these items, and whatever those cannot do without (``also``). What is
left is still there for the next merge. How to settle a conflict is in ``merging.preview``'s description."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import merging
from ..application.ports import refusals
from . import shapes


def preview(ctx: Context, repository_id: Any, source: Any, target: Any = None, *, items: list[Any] | None = None,
            settled: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with refusals():
        return shapes.plan(merging.plan(ctx, repository_id, source, target, items=items, settled=settled))


def preview_item(ctx: Context, repository_id: Any, item: UUID, source: Any, target: Any = None, *,
                 items: list[Any] | None = None, settled: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """What one item would say once merged; None when it would be gone."""
    with refusals():
        return shapes.item(merging.plan(ctx, repository_id, source, target, items=items, settled=settled), item)


def holds(ctx: Context, repository_id: Any, revision: UUID, head: UUID) -> bool:
    """Is a revision's work wholly in another one: is it that one, or behind it?"""
    return merging.holds(ctx, repository_id, revision, head)


def pick(ctx: Context, repository_id: Any, base: UUID, head: UUID, items: list[Any]) -> list[dict[str, Any]]:
    """The tree of ``base`` with only the changes made to some items up to ``head``, and what those need: ``{"id",
    "type", "parent", "content"}`` in reading order, as ``versions.put`` takes them."""
    with refusals():
        tree, _, read = merging.pick(ctx, repository_id, base, head, items)
        return [{"id": x, "type": read.types[x], "parent": tree.nodes[x].parent, "content": tree.nodes[x].content}
                for x in tree.walk()]


def merge(ctx: Context, repository_id: Any, source: Any, target: Any = None, *, source_seen: Any, target_seen: Any,
          items: list[Any] | None = None, settled: list[dict[str, Any]] | None = None, message: str = "",
          manager: bool = True) -> dict[str, Any]:
    """Merge, and answer the target's new revision. ``manager`` False refuses a protected target."""
    with refusals():
        _, made = merging.merge(ctx, repository_id, source, target, source_seen=source_seen, target_seen=target_seen,
                                items=items, settled=settled, message=message, manager=manager)
        return made
