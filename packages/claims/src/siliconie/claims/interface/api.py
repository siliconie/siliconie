"""What other packages may use of claims. A package makes its type claimable by declaring it implements
``claims.subject`` and plugging in a ``Subject`` for it (who answers, who may claim, at most how much); it listens
for ``claims.claim.decided`` to act on a decision.

    from siliconie.claims.interface import api as claims

    class Shipments(claims.Subject):
        type = "logistics.shipment"
        def against(self, subject_id): ...    # the carrier
        def claimant(self, ctx, subject_id): ...   # "place" for the shop's staff, "person" for the recipient
"""
from __future__ import annotations

from typing import Any

from ..application import filing
from ..application.ports import SUBJECT, Subject  # noqa: F401
from . import shapes


def about(subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """Every claim about something, oldest first."""
    return [shapes.claim(c) for c in filing.about(subject_type, str(subject_id))]


def claim(claim_id: Any) -> dict[str, Any] | None:
    try:
        return shapes.claim(filing.get(claim_id))
    except Exception:
        return None
