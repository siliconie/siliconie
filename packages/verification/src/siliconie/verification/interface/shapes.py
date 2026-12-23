"""How verification's records look to callers."""
from __future__ import annotations

from typing import Any

from ..application import claims
from ..application.ports import now
from ..domain import entities as e


def claim(c: e.Claim, *, full: bool = False, staff: bool = False) -> dict[str, Any]:
    out = {"id": str(c.id), "place": str(c.container_id), "own": c.own,
           "person": str(c.person_id) if c.person_id else None, "kind": c.kind, "title": c.title,
           "status": c.standing(now()), "submitted_at": c.submitted_at, "decided_at": c.decided_at,
           "valid_until": c.valid_until, "note": c.note, "revoked_reason": c.revoked_reason}
    if full:
        out.update(details=c.details, checks=c.checks, method=c.method, evidence=claims.evidence_of(c))
    if staff:
        out.update(submitted_by=str(c.submitted_by) if c.submitted_by else None,
                   reviewer=str(c.reviewer_id) if c.reviewer_id else None,
                   decided_by=str(c.decided_by) if c.decided_by else None, review_started_at=c.review_started_at)
    return out


def standing(found: dict[str, Any]) -> dict[str, Any]:
    return {"verified": bool(found), "kinds": [{"kind": k, "valid_until": v} for k, v in sorted(found.items())]}
