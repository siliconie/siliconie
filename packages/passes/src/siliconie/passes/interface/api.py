"""What other packages use: issue passes for what they sell or run, call them off, and count them. They hear who
was let in from the ``passes.admitted`` event."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import passes
from ..application.ports import refusals, store
from ..domain import rules


def issue(ctx: Context, subject_kind: str, subject_id: UUID, *, person: UUID | None = None, holder_name: str = "",
          label: str = "", gates: list[str] | None = None, valid_from: Any = None, valid_until: Any = None,
          uses_allowed: int = 1) -> dict[str, Any]:
    """A new pass in ``ctx``'s place, for one of the caller's things. Returns its id and printed code."""
    with refusals():
        p = passes.issue(ctx, subject_kind=subject_kind, subject_id=subject_id, person=person,
                         holder_name=holder_name, label=label, gates=gates, valid_from=valid_from,
                         valid_until=valid_until, uses_allowed=uses_allowed)
    return {"id": p.id, "code": rules.shown(p.code)}


def revoke(ctx: Context, pass_id: UUID, reason: str) -> None:
    with refusals():
        passes.revoke(ctx, pass_id, reason)


def revoke_all(ctx: Context, subject_kind: str, subject_id: UUID, reason: str) -> int:
    return passes.revoke_all(ctx, subject_kind, subject_id, reason)


def counts(place: UUID, subject_kind: str, subject_id: UUID) -> dict[str, int]:
    """How many passes for a thing are active, used or revoked."""
    return store().passes.counts(place, subject_kind, subject_id)


def of_subject(subject_kind: str, subject_id: UUID) -> list[dict[str, Any]]:
    return [{"id": p.id, "code": rules.shown(p.code), "person": p.person_id, "status": p.status, "uses": p.uses}
            for p in store().passes.of_subject(subject_kind, subject_id)]
