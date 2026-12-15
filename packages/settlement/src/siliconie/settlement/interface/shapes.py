"""How settlement's records are shown. Money is decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def entry(x: e.Entry) -> dict[str, Any]:
    return {"id": x.id, "payer": x.payer, "payee": x.payee, "currency": x.currency, "amount": str(x.amount),
            "kind": x.kind, "source_type": x.source_type, "source_id": x.source_id, "memo": x.memo,
            "paid_out": x.payout_id is not None, "payout": x.payout_id, "created_at": x.created_at}


def payout(p: e.Payout) -> dict[str, Any]:
    return {"id": p.id, "payer": p.payer, "payee": p.payee, "currency": p.currency, "amount": str(p.amount),
            "method": p.method, "status": p.status, "reference": p.reference, "note": p.note,
            "entries": len(p.entries), "created_at": p.created_at, "paid_at": p.paid_at}


def balance(b: dict[str, Any]) -> dict[str, Any]:
    return {**b, "owed": str(b["owed"])}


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
