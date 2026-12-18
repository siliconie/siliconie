"""Analytics' calls for other packages."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from ..application import collecting, experiments, recommending, rollups
from ..domain import entities as e

KINDS = e.KINDS
LISTING = recommending.LISTING


def record(kind: str, subject_type: str, subject_id: Any, *, person: UUID | None = None,
           container: UUID | None = None, value: Decimal | None = None, props: dict[str, Any] | None = None,
           at: datetime | None = None) -> bool:
    """Record what a package saw happen, such as a purchase. Keyed to the person only if they allow it."""
    return collecting.record(kind, subject_type, subject_id, person=person, container=container, value=value,
                             props=props, at=at)


def recommend(person: UUID | None, subject_type: str = LISTING, limit: int = 20) -> tuple[list[str], str]:
    found, how = recommending.for_person(person, subject_type, limit=limit)
    return [k for k, _ in found], how


def similar(subject_id: str, subject_type: str = LISTING, limit: int = 20) -> list[str]:
    return [k for k, _ in recommending.similar(subject_id, subject_type, limit=limit)]


def trending(subject_type: str = LISTING, container: UUID | None = None, limit: int = 20) -> list[str]:
    return [k for k, _ in recommending.trending(subject_type, container=container, limit=limit)]


def variant(code: str, who: str) -> str | None:
    return experiments.variant(code, who)


def rollup_now() -> dict[str, Any]:
    """Count and pair everything now, as the nightly job does. For tests and backfills."""
    return rollups.nightly(None)
