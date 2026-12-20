"""Reviewing a proposal and deciding on it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.merging.interface import api as merging
from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import now, signoff, store
from .proposing import get, head, held, keep, workers


def review(ctx: Context, proposal_id: Any, verdict: str, note: str, seen: Any) -> e.Proposal:
    """``good``, or ``changes`` to send it back with what should change. ``seen`` is the work's latest revision when
    the reviewer looked. Nobody reviews work they had a part in."""
    if verdict not in (e.GOOD, e.CHANGES):
        raise Rejected("verdict", "unknown")
    note = rules.text(note, "note", e.MAX_NOTE, required=verdict == e.CHANGES)
    p = held(ctx, proposal_id, "review")
    latest = head(ctx, p)
    if str(latest) != str(seen):
        raise Refused("proposals_moved_on")
    if ctx.actor.id is None or ctx.actor.id in workers(ctx, p):
        raise Refused("proposals_own_work")
    store().reviews.add(e.Review(id=new_id(), proposal_id=p.id, verdict=verdict, head_id=latest, note=note,
                                 person_id=ctx.actor.id, created_at=now()))
    return send_back(ctx, p) if verdict == e.CHANGES else p


def send_back(ctx: Context, p: e.Proposal, what: str = "returned") -> e.Proposal:
    p.status = e.RETURNED
    _unask(ctx, p)
    return keep(ctx, p, what)


def _unask(ctx: Context, p: e.Proposal) -> None:
    signs = signoff(ctx, p)
    if signs is not None:
        signs.drop(ctx, p)


def preview(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    """What accepting would do to the target."""
    p = get(ctx, proposal_id)
    return merging.preview(ctx, p.repository_id, p.source_id, p.target_id, **given)


def preview_item(ctx: Context, proposal_id: Any, item: UUID, **given: Any) -> dict[str, Any] | None:
    p = get(ctx, proposal_id)
    return merging.preview_item(ctx, p.repository_id, item, p.source_id, p.target_id, **given)


def accept(ctx: Context, proposal_id: Any, *, source_seen: Any, target_seen: Any, items: list[Any] | None = None,
           settled: list[dict[str, Any]] | None = None, note: str = "", finish: bool = False,
           manager: bool = False) -> tuple[e.Proposal, dict[str, Any]]:
    """Take the work into the target: all of it, or only ``items``. What was left stays open to be taken later, or
    with ``finish`` is turned down, which needs a ``note``."""
    note = rules.text(note, "note", e.MAX_NOTE)
    p = held(ctx, proposal_id, "accept")
    signs = signoff(ctx, p)
    if signs is not None and signs.state(ctx, p) != "approved":
        raise Refused("proposals_not_signed_off")
    made = merging.merge(ctx, p.repository_id, p.source_id, p.target_id, source_seen=source_seen,
                         target_seen=target_seen, items=items, settled=settled, message=f"#{p.number} {p.title}",
                         manager=manager)
    whole = made["merged"] is not None
    if finish and not whole and not note:
        raise Rejected("note", "required")
    latest, at = head(ctx, p), now()
    store().acceptances.add(e.Acceptance(id=new_id(), proposal_id=p.id, repository_id=p.repository_id,
                                         revision_id=made["id"], whole=whole, note=note, person_id=ctx.actor.id,
                                         created_at=at))
    good = [r.person_id for r in rules.standing(p, store().reviews.of(p.id), latest) if r.verdict == e.GOOD]
    agreed = signs.agreed(ctx, p) if signs is not None else []
    store().credits.add([
        e.Credit(id=new_id(), repository_id=p.repository_id, proposal_id=p.id, revision_id=made["id"], role=role,
                 person_id=person, created_at=at)
        for person, role in rules.credits(workers(ctx, p), [*good, *agreed], ctx.actor.id)])
    if whole or finish:
        return _finished(ctx, p, e.ACCEPTED, note, made["id"]), made
    return keep(ctx, p, "partly", made["id"]), made


def refuse(ctx: Context, proposal_id: Any, note: str) -> e.Proposal:
    note = rules.text(note, "note", e.MAX_NOTE, required=True)
    p = held(ctx, proposal_id, "refuse")
    _unask(ctx, p)
    return _finished(ctx, p, e.REFUSED, note)


def withdraw(ctx: Context, proposal_id: Any) -> e.Proposal:
    p = held(ctx, proposal_id, "withdraw")
    _unask(ctx, p)
    return _finished(ctx, p, e.WITHDRAWN)


def replace(ctx: Context, proposal_id: Any, by: Any, note: str = "") -> e.Proposal:
    """Another proposal of the repository does the same, better."""
    note = rules.text(note, "note", e.MAX_NOTE)
    p = held(ctx, proposal_id, "replace")
    other = get(ctx, by)
    if other.id == p.id or other.repository_id != p.repository_id or other.status not in (
            e.OPEN, e.RETURNED, e.ACCEPTED):
        raise Rejected("by", "proposals_cannot_replace")
    p.replaced_by = other.id
    _unask(ctx, p)
    return _finished(ctx, p, e.REPLACED, note)


def _finished(ctx: Context, p: e.Proposal, status: str, note: str = "", revision: UUID | None = None
              ) -> e.Proposal:
    p.status, p.note, p.decided_by, p.decided_at = status, note, ctx.actor.id, now()
    if p.made_branch and versions.repository(ctx, p.repository_id)["status"] == "active":
        versions.branch_change(ctx, p.repository_id, p.source_id, closed=True)
    return keep(ctx, p, status if p.sent_at else "", revision)  # nobody was told of a draft


def signed(ctx: Context, p: e.Proposal) -> str | None:
    """Where its sign-off stands; None where none is wanted or it is not asked."""
    signs = signoff(ctx, p) if p.status in (e.OPEN, e.RETURNED) else None
    return signs.state(ctx, p) if signs is not None else None
