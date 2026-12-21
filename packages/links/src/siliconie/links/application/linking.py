"""Making, deciding and removing links, and reading those of one thing.

Who may do what comes from the things a link joins: a person must see both ends; one who may change the thing it goes
from makes a link that stands, others suggest one. Nobody sees a link to something they may not see."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import ports
from .events import LinkDecided, LinkMade, LinkRemoved
from .ports import End, as_uuid, end_of, kind_of, now, store

Key = tuple[str, str]


class Seen:
    """A thing the person may see, with the plug-in that vouches for it."""

    def __init__(self, ctx: Any, type_: Any, thing_id: Any, side: str) -> None:
        kind = rules.end_type(type_, f"{side}_type")
        tid = rules.end_id(thing_id, f"{side}_id")
        plugin = end_of(kind)
        if plugin is None:
            raise Rejected(f"{side}_type", "links_type_unknown")
        place = plugin.place(ctx, tid)
        if place is None or not plugin.can_see(ctx, tid):
            raise Refused("no_such_thing")
        self.plugin: End = plugin
        self.place: UUID = place if isinstance(place, UUID) else UUID(str(place))
        self.end = e.End(kind, tid, str(plugin.within(ctx, tid) or "")[: e.MAX_ID])
        self._ctx = ctx

    @property
    def key(self) -> Key:
        return self.end.key

    def can_link(self) -> bool:
        return bool(self._ctx.actor.system or self.plugin.can_link(self._ctx, self.end.id))


def visible(ctx: Any, keys: Iterable[Key]) -> set[Key]:
    """Which of these things the person may see."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for t, i in set(keys):
        by_type[t].append(i)
    out: set[Key] = set()
    for t, ids in by_type.items():
        plugin = end_of(t)
        if plugin is not None:
            out |= {(t, i) for i in plugin.visible(ctx, ids)}
    return out


def about(ctx: Any, keys: Iterable[Key]) -> dict[Key, dict[str, Any]]:
    by_type: dict[str, list[str]] = defaultdict(list)
    for t, i in set(keys):
        by_type[t].append(i)
    out: dict[Key, dict[str, Any]] = {}
    for t, ids in by_type.items():
        plugin = end_of(t)
        told = plugin.about(ctx, ids) if plugin is not None else {}
        out.update({(t, i): told.get(i) or {} for i in ids})
    return out


def _room(spec: e.KindRules, source: e.End, target: e.End) -> None:
    """May a link of this kind stand between these two? Suggestions count for nothing here: only links that stand."""
    s = store().links
    if s.count_from(source.key, e.CONFIRMED) >= e.MAX_FROM:
        raise Refused("links_too_many")
    if spec.acyclic and rules.circles(source, target, lambda keys: s.onward(spec.name, keys)):
        raise Refused("links_circle")


# -- making ---------------------------------------------------------------------------------------------------------
def create(ctx: Context, kind: Any, from_type: Any, from_id: Any, to_type: Any, to_id: Any, note: Any = "") -> e.Link:
    """A link that stands, or a suggestion when the person may only see the thing it goes from."""
    k = kind_of(kind)
    said = rules.note(note)
    source, target = Seen(ctx, from_type, from_id, "from"), Seen(ctx, to_type, to_id, "to")
    spec = k.rules()
    rules.fits(spec, source.end, target.end)
    s = store()
    stands = source.can_link()
    s.links.hold(spec.name, [source.key, target.key], whole=spec.acyclic)
    if rules.duplicate(spec, s.links.standing(spec.name, source.key, target.key),
                       s.links.standing(spec.name, target.key, source.key)):
        raise Refused("links_already")
    _room(spec, source.end, target.end)
    if not stands and s.links.count_from(source.key, e.SUGGESTED) >= e.MAX_WAITING:
        raise Refused("links_too_many_waiting")
    at = now()
    link = e.Link(id=new_id(), container_id=source.place, kind=spec.name, from_type=source.end.type,
                  from_id=source.end.id, to_type=target.end.type, to_id=target.end.id,
                  from_within=source.end.within, to_within=target.end.within,
                  status=e.CONFIRMED if stands else e.SUGGESTED, note=said,
                  created_by=None if ctx.actor.system else ctx.actor.id, created_at=at)
    s.links.add(link)
    ctx.emit(LinkMade(link=link.id, container=link.container_id, kind=link.kind, from_type=link.from_type,
                      from_id=link.from_id, to_type=link.to_type, to_id=link.to_id, status=link.status,
                      by=link.created_by))
    return link


def get(ctx: Context, link_id: Any, *, lock: bool = False) -> tuple[e.Link, Seen]:
    """A link the person may see: both its ends."""
    found = store().links.get(as_uuid(link_id, "no_such_link"), lock=lock)
    if found is None:
        raise Refused("no_such_link")
    try:
        source = Seen(ctx, found.from_type, found.from_id, "from")
        Seen(ctx, found.to_type, found.to_id, "to")
    except (Refused, Rejected):
        raise Refused("no_such_link") from None
    return found, source


def decide(ctx: Context, link_id: Any, accept: bool) -> e.Link:
    """Confirm or reject a suggestion, by someone who may link from the thing it goes from. Links made since it was
    suggested may leave no room for it: then it can only be rejected."""
    link, _ = get(ctx, link_id)
    kind = ports.kinds().get(link.kind)
    spec = kind.rules() if kind is not None else e.KindRules(link.kind)
    s = store()
    s.links.hold(spec.name, [link.source.key, link.target.key], whole=spec.acyclic)
    link, source = get(ctx, link_id, lock=True)
    if link.status != e.SUGGESTED:
        raise Refused("links_not_suggested")
    if not source.can_link():
        raise Refused("links_may_not_decide")
    if accept:
        if spec.symmetric and s.links.standing(spec.name, link.target.key, link.source.key) == e.CONFIRMED:
            raise Refused("links_already")
        _room(spec, link.source, link.target)
    link.status = e.CONFIRMED if accept else e.REJECTED
    link.decided_by, link.decided_at = (None if ctx.actor.system else ctx.actor.id), now()
    s.links.save(link)
    ctx.emit(LinkDecided(link=link.id, container=link.container_id, kind=link.kind, status=link.status,
                         suggested_by=link.created_by, by=link.decided_by))
    return link


def remove(ctx: Context, link_id: Any) -> None:
    """By someone who may link from the thing it goes from; a suggestion also by who made it."""
    link, source = get(ctx, link_id, lock=True)
    own = link.status == e.SUGGESTED and link.created_by is not None and link.created_by == ctx.actor.id
    if not (own or source.can_link()):
        raise Refused("links_may_not_remove")
    store().links.remove(link.id)
    ctx.emit(LinkRemoved(link=link.id, container=link.container_id, kind=link.kind,
                         by=None if ctx.actor.system else ctx.actor.id))


# -- reading --------------------------------------------------------------------------------------------------------
def listed(ctx: Context, type_: Any, thing_id: Any, *, kinds: list[str] | None = None, status: str = "",
           after: str | None = None, limit: int = 50) -> list[e.Link]:
    """The thing's links both ways, oldest first, whose other end the person may see. Rejected suggestions only
    when asked for, and only to those who may link from the thing."""
    thing = Seen(ctx, type_, thing_id, "thing")
    wanted = [kind_of(k).kind for k in kinds or []]
    if status and status not in e.STATUSES:
        raise Rejected("status", "links_bad_status")
    statuses = [status] if status else [e.CONFIRMED, e.SUGGESTED]
    if e.REJECTED in statuses and not thing.can_link():
        return []
    out: list[e.Link] = []
    while len(out) < limit:
        found = store().links.of(thing.key, kinds=wanted, statuses=statuses, after=after, limit=limit)
        if not found:
            break
        seen = visible(ctx, [x.other(thing.key).key for x in found])
        out += [x for x in found if x.other(thing.key).key in seen]
        after = str(found[-1].id)
        if len(found) < limit:
            break
    return out[:limit]


def mapped(ctx: Context, type_: Any, thing_id: Any, *, depth: int = 1, kinds: list[str] | None = None,
           suggested: bool = False) -> dict[str, Any]:
    """The things around one, up to ``depth`` steps out, and the links between them. Things the person may not
    see are left out, with their links. ``cut`` says the map stopped at its size."""
    if not 1 <= int(depth) <= e.MAX_DEPTH:
        raise Rejected("depth", "links_too_deep")
    thing = Seen(ctx, type_, thing_id, "thing")
    wanted = [kind_of(k).kind for k in kinds or []]
    statuses = [e.CONFIRMED, e.SUGGESTED] if suggested else [e.CONFIRMED]
    nodes: dict[Key, int] = {thing.key: 0}
    edges: dict[UUID, e.Link] = {}
    hidden: set[Key] = set()
    frontier, cut = [thing.key], False
    for step in range(1, int(depth) + 1):
        if not frontier:
            break
        found = store().links.around(frontier, kinds=wanted, statuses=statuses, limit=e.MAX_MAP * 4)
        fresh = {k for x in found for k in (x.source.key, x.target.key)} - nodes.keys() - hidden
        seen = visible(ctx, fresh)
        hidden |= fresh - seen
        frontier = []
        for key in sorted(seen):
            if len(nodes) >= e.MAX_MAP:
                cut = True
                break
            nodes[key] = step
            frontier.append(key)
        for x in found:
            if x.source.key in nodes and x.target.key in nodes:
                edges[x.id] = x
        if len(found) >= e.MAX_MAP * 4:
            cut = True
    # those between the outermost things too, which no step went on from
    across = store().links.between(list(nodes), kinds=wanted, statuses=statuses, limit=e.MAX_MAP * 4)
    edges.update({x.id: x for x in across})
    cut = cut or len(across) >= e.MAX_MAP * 4
    told = about(ctx, nodes)
    return {"nodes": [{"type": k[0], "id": k[1], "step": d, **told.get(k, {})} for k, d in nodes.items()],
            "links": list(edges.values()), "cut": cut}


# -- for the packages that own things --------------------------------------------------------------------------------
def forget(type_: str, thing_id: str) -> int:
    return store().links.forget((type_, str(thing_id)))


def forget_within(type_: str, within: str) -> int:
    return store().links.forget_within(type_, str(within))
