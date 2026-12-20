"""Making a proposal, working on it and sending it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, new_id

from siliconie.merging.interface import api as merging
from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ProposalChanged
from .ports import as_uuid, now, signoff, store

WORKED = 2000  # revisions of a branch read to see who worked on it


def get(ctx: Context, proposal_id: Any, *, lock: bool = False) -> e.Proposal:
    found = store().proposals.get(as_uuid(proposal_id, "no_such_proposal"), lock=lock)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_proposal")
    return found


def held(ctx: Context, proposal_id: Any, step: str) -> e.Proposal:
    """Held for a step that may be taken now."""
    found = get(ctx, proposal_id, lock=True)
    rules.ready(found, step, ctx.actor.id)
    return found


def keep(ctx: Context, p: e.Proposal, what: str = "", revision: UUID | None = None) -> e.Proposal:
    p.updated_at = now()
    store().proposals.save(p)
    if what:
        ctx.emit(ProposalChanged(proposal=p.id, repository=p.repository_id, container=p.container_id, kind=p.kind,
                                 number=p.number, what=what, status=p.status, author=p.author_id, by=ctx.actor.id,
                                 revision=revision))
    return p


def head(ctx: Context, p: e.Proposal) -> UUID | None:
    """The latest revision of the work."""
    return versions.branch(ctx, p.repository_id, p.source_id)["head"]


def create(ctx: Context, repository_id: Any, title: str, description: str = "", *, source: Any = None,
           target: Any = None, at: Any = None, any_branch: bool = False) -> e.Proposal:
    """From a branch of the person's own (anybody's with ``any_branch``), or a new one started from the target, or
    from its earlier revision ``at``."""
    repo = versions.repository(ctx, repository_id)
    if repo["status"] != "active":
        raise Refused("versions_archived")
    title = rules.text(title, "title", e.MAX_TITLE, required=True)
    description = rules.text(description, "description", e.MAX_DESCRIPTION)
    into = versions.branch(ctx, repo["id"], target)
    if into["status"] != "open":
        raise Refused("versions_branch_closed")
    number = None
    if source is not None:
        out = versions.branch(ctx, repo["id"], source)
        if out["id"] == into["id"]:
            raise Rejected("source", "proposals_same_branch")
        if out["id"] == repo["main"]:
            raise Rejected("source", "proposals_from_main")
        if out["status"] != "open":
            raise Refused("versions_branch_closed")
        if not any_branch and out["created_by"] != ctx.actor.id:
            raise Refused("proposals_not_your_branch")
        if store().proposals.live_on(out["id"]) is not None:
            raise Refused("proposals_branch_taken")
        number = store().proposals.number(repo["id"])
    else:
        number = store().proposals.number(repo["id"])
        out = _start(ctx, repo["id"], number, at or into["id"])
    made = e.Proposal(id=new_id(), repository_id=repo["id"], container_id=ctx.container.id, kind=repo["kind"],
                      number=number, title=title, description=description, source_id=out["id"], target_id=into["id"],
                      made_branch=source is None, author_id=ctx.actor.id, created_at=now(), updated_at=now())
    if not store().proposals.add(made):
        raise Refused("proposals_branch_taken")
    return made


def _start(ctx: Context, repository_id: UUID, number: int, at: UUID) -> dict[str, Any]:
    for name in (f"proposal-{number}", f"proposal-{number}-{new_id().hex[-8:]}"):
        try:
            return versions.branch_start(ctx, repository_id, name, at)
        except Invalid as exc:  # somebody called theirs that
            if exc.fields != {"name": "taken"}:
                raise
    raise Rejected("title", "taken")


def change(ctx: Context, proposal_id: Any, given: dict[str, Any]) -> e.Proposal:
    p = held(ctx, proposal_id, "change")
    if "title" in given:
        p.title = rules.text(given["title"], "title", e.MAX_TITLE, required=True)
    if "description" in given:
        p.description = rules.text(given["description"], "description", e.MAX_DESCRIPTION)
    return keep(ctx, p)


def save(ctx: Context, proposal_id: Any, changes: list[dict[str, Any]], seen: Any, message: str) -> dict[str, Any]:
    """Save to the proposal's branch. Its author may, also without the right to save elsewhere."""
    p = held(ctx, proposal_id, "change")
    made = versions.save(ctx, p.repository_id, changes, branch=p.source_id, seen=seen, message=message, manager=False)
    keep(ctx, p)
    return made


def put(ctx: Context, proposal_id: Any, items: list[dict[str, Any]], merged: Any, message: str) -> dict[str, Any]:
    """Make a whole tree, from another repository, the work."""
    p = held(ctx, proposal_id, "change")
    made = versions.put(ctx, p.repository_id, items, branch=p.source_id, merged=merged, copied=True, message=message,
                        manager=False)
    keep(ctx, p)
    return made


def catch_up(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    """Bring what the target got since into the proposal, so its author settles what both changed."""
    p = held(ctx, proposal_id, "change")
    made = merging.merge(ctx, p.repository_id, p.target_id, p.source_id, manager=False, **given)
    keep(ctx, p)
    return made


def behind(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    """What catching up would do."""
    p = held(ctx, proposal_id, "change")
    return merging.preview(ctx, p.repository_id, p.target_id, p.source_id, **given)


def send(ctx: Context, proposal_id: Any) -> e.Proposal:
    """Ask for it to be taken in: the first time, after changes were asked for, or when the work changed since."""
    p = held(ctx, proposal_id, "send")
    latest, signs = head(ctx, p), signoff(ctx, p)
    stale = signs is not None and signs.state(ctx, p) == "needed"
    if p.status == e.OPEN and p.sent_head == latest and not stale:
        raise Refused("proposals_already_sent")
    merging.preview(ctx, p.repository_id, p.source_id, p.target_id)  # refuses when there is nothing to take
    p.status, p.sent_head, p.sent_at = e.OPEN, latest, now()
    keep(ctx, p, "sent")
    if signs is not None and signs.state(ctx, p) != "approved":
        signs.ask(ctx, p)
    return p


def workers(ctx: Context, p: e.Proposal) -> list[UUID]:
    """The author, and everybody else who saved work on the branch."""
    found = [p.author_id] if p.author_id else []
    after, read = None, 0
    while read < WORKED:
        page = versions.history(ctx, p.repository_id, p.source_id, after=after, limit=100)
        own = [r for r in page if r["branch"] == p.source_id]
        found += [r["created_by"] for r in own if r["created_by"] and r["how"] != "merge"]
        if len(own) < 100:
            break
        after, read = own[-1]["id"], read + len(own)
    return list(dict.fromkeys(found))


def listed(ctx: Context, repository_id: UUID | None, status: str, mine: bool, all_drafts: bool, after: str | None,
           limit: int) -> list[e.Proposal]:
    """``status`` is one, ``live`` or empty for all. Kinds that their own package manages are left out."""
    if status not in ("", "live", *e.STATUSES):
        raise Rejected("status", "unknown")
    kinds = [k for k in store().proposals.kinds(ctx.container.id)
             if (versions.kind(k) or {"managed": True})["managed"] is False]
    wanted = list(e.LIVE if status == "live" else e.STATUSES if not status else (status,))
    return store().proposals.page(ctx.container.id, kinds, repository_id, wanted, ctx.actor.id if mine else None,
                                  None if all_drafts else ctx.actor.id, after, limit)
