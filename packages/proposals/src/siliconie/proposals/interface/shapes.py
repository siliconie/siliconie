"""How proposals' records are shown. People are shown by their ids, as in versions."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from siliconie.versions.interface import api as versions

from ..application import deciding
from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def proposal(p: e.Proposal) -> dict[str, Any]:
    return {"id": p.id, "repository": p.repository_id, "number": p.number, "title": p.title,
            "description": p.description, "status": p.status, "source": p.source_id, "target": p.target_id,
            "author": p.author_id, "sent_at": p.sent_at, "note": p.note, "decided_by": p.decided_by,
            "decided_at": p.decided_at, "replaced_by": p.replaced_by, "created_at": p.created_at,
            "updated_at": p.updated_at}


def review(r: e.Review, standing: set[UUID]) -> dict[str, Any]:
    return {"id": r.id, "person": r.person_id, "verdict": r.verdict, "note": r.note, "at": r.created_at,
            "head": r.head_id, "stands": r.id in standing}


def full(ctx: Context, p: e.Proposal) -> dict[str, Any]:
    """With its reviews, what was taken so far, and whether the work changed since it was sent."""
    source, target = (versions.branch(ctx, p.repository_id, x) for x in (p.source_id, p.target_id))
    reviews = store().reviews.of(p.id)
    stands = {r.id for r in rules.standing(p, reviews, source["head"])}
    return {**proposal(p), "source": source, "target": target,
            "changed_since": p.sent_head is not None and p.live and p.sent_head != source["head"],
            "signoff": deciding.signed(ctx, p), "reviews": [review(r, stands) for r in reviews],
            "taken": [{"revision": x.revision_id, "whole": x.whole, "note": x.note, "person": x.person_id,
                       "at": x.created_at} for x in store().acceptances.of(p.id)]}


def credit(x: e.Credit) -> dict[str, Any]:
    return {"id": x.id, "revision": x.revision_id, "proposal": x.proposal_id, "person": x.person_id, "role": x.role,
            "at": x.created_at}
