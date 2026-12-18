"""How promotions are shown. Money is decimal strings."""
from __future__ import annotations

from typing import Any

from ..application.ports import now
from ..domain import entities as e
from ..domain import rules


def promotion(p: e.Promotion) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "label": rules.label(p), "kind": p.kind, "code": p.code or None,
            "benefit": p.benefit, "value": str(p.value), "bundle_quantity": p.bundle_quantity or None,
            "bundle_price": str(p.bundle_price) if p.benefit == e.BUNDLE else None, "scope": p.scope,
            "targets": p.targets, "currency": p.currency, "min_subtotal": str(p.min_subtotal),
            "starts_at": p.starts_at, "ends_at": p.ends_at, "max_uses": p.max_uses,
            "max_per_person": p.max_per_person, "uses": p.uses, "status": rules.status(p, now()),
            "created_at": p.created_at, "updated_at": p.updated_at}


def deal(p: e.Promotion) -> dict[str, Any]:
    """A sale on now, as buyers see it."""
    return {"id": p.id, "label": rules.label(p), "benefit": p.benefit, "scope": p.scope, "targets": p.targets,
            "currency": p.currency, "min_subtotal": str(p.min_subtotal), "ends_at": p.ends_at}
