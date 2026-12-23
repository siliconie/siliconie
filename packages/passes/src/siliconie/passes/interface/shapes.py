"""How passes are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def passes(found: list[e.Pass], *, code: bool = True) -> list[dict[str, Any]]:
    who = names(p.person_id for p in found)
    return [{"id": p.id, "code": rules.shown(p.code) if code else None, "label": p.label,
             "subject_kind": p.subject_kind, "subject_id": p.subject_id, "person": p.person_id,
             "holder": who.get(p.person_id) or p.holder_name, "gates": p.gates or [], "valid_from": p.valid_from,
             "valid_until": p.valid_until, "uses_allowed": p.uses_allowed, "uses": p.uses, "status": p.status,
             "reason": p.reason, "issued_at": p.issued_at, "last_used_at": p.last_used_at} for p in found]


def one(p: e.Pass, *, code: bool = True) -> dict[str, Any]:
    return passes([p], code=code)[0]


def scans(found: list[e.Scan]) -> list[dict[str, Any]]:
    who = names(s.by for s in found)
    return [{"id": s.id, "pass": s.pass_id, "at": s.at, "by": who.get(s.by, ""), "gate": s.gate,
             "outcome": s.outcome, "undone": s.undone} for s in found]
