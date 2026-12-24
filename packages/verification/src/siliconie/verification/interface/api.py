"""What other packages may ask verification: whether a place or person has proved something.

    from siliconie.verification.interface import api as verification
    verification.is_verified(place_id, "business_registration")
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from ..application import claims
from ..application.ports import store


def standing(place: UUID) -> dict[str, datetime | None]:
    """Each kind the place has verified now, with until when (None: no end)."""
    return claims.standing(place=place)


def is_verified(place: UUID, kind: str | None = None) -> bool:
    """Whether the place has ``kind`` verified now; with no kind, anything at all."""
    found = claims.standing(place=place)
    return kind in found if kind else bool(found)


def person_is_verified(person: UUID, kind: str | None = None) -> bool:
    found = claims.standing(person=person)
    return kind in found if kind else bool(found)


def bring_in(place: UUID, kind: str, title: str, details: dict, status: str, *, source: str,
             submitted_at: datetime | None = None, decided_at: datetime | None = None, note: str = "",
             valid_until: datetime | None = None) -> tuple[UUID, bool]:
    """Keep a place's claim as another system decided it (``submitted``, ``verified`` or ``rejected``), once per
    ``source``. Answers the claim's id and whether it was new."""
    claim, new = claims.bring_in(place, kind, title, details, status, source=source, submitted_at=submitted_at,
                                 decided_at=decided_at, note=note, valid_until=valid_until)
    return claim.id, new


EVIDENCE = claims.FILE  # the storage purpose evidence files are kept for
EVIDENCE_LIMITS = claims.FILE_LIMITS


def evidence_labels(claim_id: UUID) -> set[str]:
    """The labels of the evidence a claim has, such as ``tin_docs``."""
    return {item.label for item in store().evidence.of(claim_id)}


def attach(claim_id: UUID, file_id: UUID, label: str) -> None:
    """Keep a file as evidence for a claim brought in from another system. The file must be a ready file of the
    claim's place, kept for ``EVIDENCE``."""
    claims.attach_brought(claim_id, file_id, label)
