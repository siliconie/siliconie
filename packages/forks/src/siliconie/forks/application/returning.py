"""Sending a copy's changes back, as a proposal in the original's place. The author there is the person who sends."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id, registry

from siliconie.merging.interface import api as merging
from siliconie.proposals.interface import api as proposals
from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain.errors import Refused
from . import copying
from .carrying import Carrier
from .ports import as_uuid, now, store

LIVE = ("draft", "open", "returned")


@dataclass
class _Ground:
    """A tree that both have: the original's revision ``theirs`` says what the copy's revision ``ours`` says."""

    theirs: UUID
    ours: UUID
    also: UUID | None = None  # another of the original's revisions that is wholly in the copy's latest


def _common(ctx: Context, there: Context | None, fork: e.Fork, head: UUID) -> _Ground:
    """The newest the two have in common: the original's revision last taken in wholly, or the copy's last changes that
    went back and were accepted as they were."""
    taken = next(x for x in store().imports.of(fork.id) if merging.holds(ctx, fork.id, x.ours, head))
    sent = [x for x in store().sents.of(fork.id) if x.theirs is not None and merging.holds(ctx, fork.id, x.ours, head)]
    if sent and there is not None:
        main = versions.branch(there, fork.origin_id)["head"]
        for x in sent:
            if merging.holds(there, fork.origin_id, x.theirs, main):
                if merging.holds(there, fork.origin_id, x.theirs, taken.theirs):
                    break
                held = merging.holds(there, fork.origin_id, taken.theirs, x.theirs)
                return _Ground(x.theirs, x.ours, None if held else taken.theirs)
    return _Ground(taken.theirs, taken.ours)


def changes(ctx: Context, repository_id: Any) -> dict[str, Any]:
    """What the copy's main branch has that the original did not get."""
    fork = copying.get(ctx, repository_id)
    head = versions.branch(ctx, fork.id)["head"]
    return versions.compare(ctx, fork.id, _common(ctx, _there(ctx, fork), fork, head).ours, head)


def send(ctx: Context, repository_id: Any, title: str, description: str = "", *, seen: Any,
         items: list[Any] | None = None) -> e.Sent:
    """Send the changes on the copy's main branch, or only those to ``items``. While the person's last ones are still
    being looked at, these take their place. ``seen`` is the main branch's latest revision when the person looked."""
    fork = copying.get(ctx, repository_id, lock=True)
    found = copying.original(ctx, fork)
    there = found.there
    if not found.here and not found.offer.returns:
        raise Refused("forks_no_returns")
    head = versions.branch(ctx, fork.id)["head"]
    if str(head) != str(seen):
        raise Refused("versions_out_of_date")
    base = _common(ctx, there, fork, head)
    common = versions.tree(ctx, fork.id, base.ours)["items"], versions.tree(there, fork.origin_id, base.theirs)["items"]
    nodes = (versions.tree(ctx, fork.id, head)["items"] if items is None
             else merging.pick(ctx, fork.id, base.ours, head, items))
    if _plain(nodes) == _plain(common[0]):
        raise Refused("forks_nothing_to_send")
    out = Carrier(fork.id, fork.kind, (ctx, fork.id), there, inward=False).carry(nodes, common)
    last = _waiting(ctx, there, fork)
    if last is None:
        p = proposals.create(there, fork.origin_id, title, description, at=base.theirs)
        last = e.Sent(id=new_id(), fork_id=fork.id, proposal_id=p["id"], ours=head, person_id=ctx.actor.id,
                      created_at=now())
        store().sents.add(last)
    else:
        p = proposals.update(there, last.proposal_id, title=title, description=description)
    at = versions.branch(there, fork.origin_id, p["source"])["head"]
    # what the tree stands on, so that the original sees nothing it already has as a change
    merged = next((x for x in (base.also if items is None else None, base.theirs)
                   if x is not None and not merging.holds(there, fork.origin_id, x, at)), None)
    same = False
    try:
        at = proposals.put(there, last.proposal_id, out, merged=merged)["id"]
    except Conflict as exc:
        if exc.code != "versions_nothing_changed":
            raise
        same = p["status"] == "open"  # only the words around it are new
    last.ours, last.theirs = head, at if items is None else None
    store().sents.save(last)
    if not same:
        proposals.send(there, last.proposal_id)
    return last


def _plain(nodes: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [(x["id"], x["parent"], x["content"]) for x in nodes]


def _waiting(ctx: Context, there: Context, fork: e.Fork) -> e.Sent | None:
    """The person's own that is not decided yet."""
    for x in store().sents.of(fork.id):
        if x.person_id is not None and x.person_id == ctx.actor.id:
            p = _shown(there, x)
            if p is not None and p["status"] in LIVE:
                return x
    return None


def _shown(there: Context, sent: e.Sent) -> dict[str, Any] | None:
    try:
        return proposals.show(there, sent.proposal_id)
    except NotFound:
        return None


def _there(ctx: Context, fork: e.Fork) -> Context | None:
    place = registry.one("kernel.container_directory").resolve(fork.origin_place)
    return replace(ctx, container=place) if place is not None else None


def listed(ctx: Context, repository_id: Any) -> list[tuple[e.Sent, dict[str, Any] | None]]:
    """What was sent, newest first, and how it stands there; None once the original is gone."""
    fork = copying.get(ctx, repository_id)
    there = _there(ctx, fork)
    return [(x, _shown(there, x) if there else None) for x in store().sents.of(fork.id)]


def withdraw(ctx: Context, sent_id: Any) -> None:
    """Take back what the person sent, also when the original is no longer offered."""
    sent = store().sents.get(as_uuid(sent_id, "no_such_sent"))
    if sent is None:
        raise Refused("no_such_sent")
    there = _there(ctx, copying.get(ctx, sent.fork_id))
    if there is None:
        raise Refused("forks_original_gone")
    proposals.withdraw(there, sent.proposal_id)
