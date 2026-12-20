"""Copying a repository, and taking in what the original got since."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, new_id

from siliconie.merging.interface import api as merging
from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain import licences
from ..domain.errors import Refused, Rejected
from . import offering
from .carrying import Carrier
from .events import ForkMade
from .ports import as_uuid, now, store

BRANCH = "original"


def get(ctx: Context, repository_id: Any, *, lock: bool = False) -> e.Fork:
    """The copy, by its repository."""
    found = store().forks.get(as_uuid(repository_id, "no_such_fork"), lock=lock)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_fork")
    return found


def copy(ctx: Context, original_id: Any, *, title: str = "", licence: str = "", at: Any = None,
         subject_type: str = "", subject_id: Any = "") -> e.Fork:
    """A repository of this place with the original's tree as it is now, or as it was at a revision its main branch
    went through. Its history starts here."""
    found = offering.reach(ctx, original_id)
    repo, there = found.repository, found.there
    head = versions.branch(there, repo["id"])["head"]
    if head is None:
        raise Refused("forks_nothing_to_copy")
    shown = versions.tree(there, repo["id"], at or head)
    if at and not merging.holds(there, repo["id"], shown["revision"]["id"], head):
        raise Rejected("at", "forks_not_on_main")  # it may be a draft that its people did not mean to share
    if not shown["items"]:
        raise Refused("forks_nothing_to_copy")
    came = store().forks.get(repo["id"])
    credits = [{"repository": str(repo["id"]), "title": repo["title"], "revision": str(shown["revision"]["id"]),
                "number": shown["revision"]["number"], "licence": found.offer.licence, "note": found.offer.note,
                "attribution": found.offer.attribution, "bound": not found.here}, *(came.credits if came else [])]
    licence = licence or found.offer.licence
    if licence == licences.OWN:  # those are somebody else's words
        licence = "reserved"
    licences.known(licence)
    licences.allowed(licence, offering.bound(credits))
    made = versions.create(ctx, repo["kind"], title or repo["title"], repo["description"], subject_type=subject_type,
                           subject_id=subject_id)
    nodes = Carrier(made["id"], repo["kind"], (there, repo["id"]), ctx, inward=True).carry(shown["items"])
    ours = versions.put(ctx, made["id"], nodes, copied=True, seen=None)
    line = versions.branch_start(ctx, made["id"], BRANCH)
    versions.branch_change(ctx, made["id"], line["id"], protected=True)
    fork = e.Fork(id=made["id"], container_id=ctx.container.id, kind=repo["kind"], origin_id=repo["id"],
                  origin_place=there.container.id, branch_id=line["id"], credits=credits, created_by=ctx.actor.id,
                  created_at=now())
    store().forks.add(fork)
    store().offers.put(e.Offer(made["id"], ctx.container.id, licence=licence, updated_by=ctx.actor.id,
                               updated_at=now()))
    _imported(fork.id, shown["revision"], ours["id"])
    ctx.emit(ForkMade(repository=fork.id, container=fork.container_id, kind=fork.kind, origin=fork.origin_id,
                      origin_container=fork.origin_place, person=ctx.actor.id))
    return fork


def _imported(fork_id: UUID, theirs: dict[str, Any], ours: UUID) -> None:
    store().imports.add(e.Import(id=new_id(), fork_id=fork_id, theirs=theirs["id"], number=theirs["number"],
                                 ours=ours, created_at=now()))


def original(ctx: Context, fork: e.Fork) -> offering.Original:
    """The original, where it is still there and still offered to the person."""
    try:
        return offering.reach(ctx, fork.origin_id)
    except Refused:
        raise Refused("forks_original_gone") from None


def news(ctx: Context, repository_id: Any) -> dict[str, Any] | None:
    """What the original got since it was last fetched; None for nothing."""
    fork = get(ctx, repository_id)
    found, last = original(ctx, fork), store().imports.of(fork.id)[0]
    head = versions.branch(found.there, fork.origin_id)["head"]
    return None if head == last.theirs else versions.compare(found.there, fork.origin_id, last.theirs, head)


def fetch(ctx: Context, repository_id: Any) -> e.Fork:
    """Bring the branch that holds the original up to date. Nothing on the copy's own branches changes."""
    fork = get(ctx, repository_id, lock=True)
    found, last = original(ctx, fork), store().imports.of(fork.id)[0]
    shown = versions.tree(found.there, fork.origin_id)
    if shown["revision"]["id"] == last.theirs:
        return fork
    common = (versions.tree(found.there, fork.origin_id, last.theirs)["items"],
              versions.tree(ctx, fork.id, last.ours)["items"])
    nodes = Carrier(fork.id, fork.kind, (found.there, fork.origin_id), ctx, inward=True).carry(shown["items"], common)
    line = versions.branch(ctx, fork.id, fork.branch_id)
    if line["status"] != "open":
        _open(ctx, fork)
    try:
        ours = versions.put(ctx, fork.id, nodes, branch=fork.branch_id, copied=True)["id"]
    except Conflict as exc:  # it came back to what it was
        if exc.code != "versions_nothing_changed":
            raise
        ours = line["head"]
    _imported(fork.id, shown["revision"], ours)
    return fork


def _open(ctx: Context, fork: e.Fork) -> None:
    """Somebody closed the branch; its name may be taken since."""
    for name in (None, f"{BRANCH}-{new_id().hex[-8:]}"):
        try:
            versions.branch_change(ctx, fork.id, fork.branch_id, name=name, closed=False)
            return
        except Invalid:
            if name:
                raise


def preview(ctx: Context, repository_id: Any, **given: Any) -> dict[str, Any]:
    """What taking in the original as it was last fetched would do."""
    fork = get(ctx, repository_id)
    return merging.preview(ctx, fork.id, fork.branch_id, **given)


def update(ctx: Context, repository_id: Any, *, manager: bool, **given: Any) -> dict[str, Any]:
    fork = get(ctx, repository_id, lock=True)
    return merging.merge(ctx, fork.id, fork.branch_id, manager=manager, **given)


def listed(ctx: Context, after: str | None, limit: int) -> list[e.Fork]:
    """Newest first. Kinds that their own package manages are left out."""
    kinds = [k for k in store().forks.kinds(ctx.container.id)
             if (versions.kind(k) or {"managed": True})["managed"] is False]
    return store().forks.page(ctx.container.id, kinds, after, limit)
