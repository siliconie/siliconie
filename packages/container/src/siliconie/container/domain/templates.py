"""Templates: the plan of a container tree. Templates compose, so a plan is walked through its children. Being a
part of another template takes nothing from a template: it can still be built where its kind may go, and anywhere
on its own when it is ``standalone``.

A plan is good when it has no loop, every kind may sit where the plan puts it, it is no deeper than MAX_DEPTH and
it makes no more than MAX_NODES containers."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from .entities import Kind, Template, TemplateChild
from .errors import Blocked, Rejected
from .rules import check_placement

MAX_DEPTH = 8
MAX_NODES = 200


@dataclass(frozen=True)
class Node:
    template: Template
    name: str
    depth: int  # the top container is 1
    parent: int | None  # the index in the plan of the node it sits in


def plan(top: Template, templates: Mapping[UUID, Template], children: Mapping[UUID, list[TemplateChild]], *,
         name: str = "") -> list[Node]:
    """The containers a build makes, parents before children."""
    nodes: list[Node] = []

    def visit(t: Template, label: str, depth: int, parent: int | None, seen: tuple[UUID, ...]) -> None:
        if t.id in seen:
            raise Blocked("template_loop", "This template contains itself.")
        if depth > MAX_DEPTH:
            raise Blocked("template_too_deep", "This template is too deep.")
        if len(nodes) >= MAX_NODES:
            raise Blocked("template_too_big", "This template makes too many containers.")
        nodes.append(Node(t, label or t.name, depth, parent))
        here = len(nodes) - 1
        for c in sorted(children.get(t.id, []), key=lambda c: (c.order, str(c.id))):
            sub = templates.get(c.child_id)
            if sub is None:
                raise Rejected("children", "unknown_template")
            visit(sub, c.name, depth + 1, here, (*seen, t.id))

    visit(top, name, 1, None, ())
    return nodes


def check_plan(nodes: list[Node], kinds: Mapping[str, Kind], parent_kind: str | None) -> None:
    """Every container of the plan may sit where the plan puts it; the top one under ``parent_kind`` (None: as a
    root)."""
    for n in nodes:
        above = parent_kind if n.parent is None else nodes[n.parent].template.kind
        alone = n.parent is None and n.template.standalone
        check_placement(kinds.get(n.template.kind), kinds, above, standalone=alone)


def contains(top: UUID, other: UUID, children: Mapping[UUID, list[TemplateChild]]) -> bool:
    """Whether the template ``top`` is ``other`` or has it somewhere below."""
    stack, seen = [top], set()
    while stack:
        t = stack.pop()
        if t == other:
            return True
        if t in seen:
            continue
        seen.add(t)
        stack.extend(c.child_id for c in children.get(t, []))
    return False
