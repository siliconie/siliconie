"""How claims are shown. Money is decimal strings."""
from __future__ import annotations

from typing import Any

from ..application.ports import subject_of
from ..domain import entities as e


def _label(c: e.Claim) -> str:
    """The label kept on the claim; for one filed before labels were kept, the subject's own."""
    if c.subject_label:
        return c.subject_label
    try:
        return str(subject_of(c.subject_type).label(c.subject_id) or "")
    except Exception:  # the subject's package is gone, or cannot say
        return ""


def claim(c: e.Claim) -> dict[str, Any]:
    return {"id": c.id, "against": c.container_id, "subject_type": c.subject_type, "subject_id": c.subject_id,
            "subject_label": _label(c), "kind": c.kind, "amount": str(c.amount), "currency": c.currency,
            "description": c.description, "files": c.files, "status": c.status, "for_place": c.claimant_place,
            "approved_amount": None if c.approved_amount is None else str(c.approved_amount),
            "decision": c.decision, "decided_at": c.decided_at, "paid_at": c.paid_at,
            "paid_reference": c.paid_reference, "created_at": c.created_at}


def named(found: Any, *fields: str) -> Any:
    """Adds each place's name beside its id (``<field>_name``), where the platform keeps places: one lookup."""
    from siliconie.kernel import ConfigurationError, registry

    try:
        registry.contract("container.store")  # declared only where the container package is installed
    except ConfigurationError:
        return found
    from siliconie.container.interface import api as containers

    add = getattr(containers, "with_names", None)
    return add(found, *fields) if add else found
