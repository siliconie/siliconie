"""What bidders are called: their place's name, or their own."""
from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity

from ..domain import entities as e


def people(ids: Iterable[UUID | None]) -> dict[UUID, str]:
    wanted = list(dict.fromkeys(p for p in ids if p is not None))
    found: dict[UUID, str] = {}
    for at in range(0, len(wanted), 500):
        found |= {k: a.display_name for k, a in identity.actors(wanted[at:at + 500]).items()}
    return found


def bidders(bids: list[e.Bid]) -> dict[UUID, str]:
    """By bid."""
    places = containers.names(b.place_id for b in bids if b.place_id is not None)
    persons = people(b.person_id for b in bids if b.place_id is None)
    return {b.id: (places.get(b.place_id, "") if b.place_id else persons.get(b.person_id, "")) for b in bids}
