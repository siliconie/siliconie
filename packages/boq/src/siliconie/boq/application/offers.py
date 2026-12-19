"""Offers against a version. The package that owns the bid or quotation calls these, having decided who may."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import versions
from .ports import as_uuid, now, store


def get(offer_id: Any, *, lock: bool = False) -> e.Offer:
    offers = store().offers
    key = as_uuid(offer_id, "no_such_offer")
    found = offers.locked(key) if lock else offers.get(key)
    if found is None:
        raise Refused("no_such_offer")
    return found


def start(version_id: Any, subject_type: str, subject_id: Any) -> e.Offer:
    version = versions.get(None, version_id)
    offer = e.Offer(id=new_id(), version_id=version.id, container_id=version.container_id,
                    subject_type=rules.text(subject_type, "subject_type", 100, required=True),
                    subject_id=rules.text(subject_id, "subject_id", 100, required=True), created_at=now())
    _price(offer, version, rules.offer_lines(version, []))
    store().offers.add(offer)
    return offer


def _price(offer: e.Offer, version: e.Version, lines: list[e.OfferLine]) -> None:
    offer.lines = lines
    offer.total = rules.offered_total(lines)
    offer.complete = not rules.missing(version, lines)


def _draft(offer_id: Any) -> e.Offer:
    offer = get(offer_id, lock=True)
    if offer.status != e.DRAFT:
        raise Refused("boq_offer_submitted")
    return offer


def put(offer_id: Any, lines: Any, note: str | None = None) -> e.Offer:
    """Replace a draft offer's rates."""
    offer = _draft(offer_id)
    version = versions.get(None, offer.version_id)
    _price(offer, version, rules.offer_lines(version, lines))
    if note is not None:
        offer.note = rules.text(note, "note", 4000)
    store().offers.save(offer)
    return offer


def submit(offer_id: Any, *, partial: bool = False) -> e.Offer:
    """It changes no more. One that leaves items out is refused unless ``partial`` is allowed; one that prices
    nothing itself always is."""
    offer = _draft(offer_id)
    version = versions.get(None, offer.version_id)
    left_out = rules.missing(version, offer.lines)
    if left_out and (not partial or not rules.prices_something(version, offer.lines)):
        raise Refused("boq_offer_incomplete", left_out)
    offer.status, offer.submitted_at = e.SUBMITTED, now()
    store().offers.save(offer)
    return offer


def revise(offer_id: Any, lines: Any, note: str = "") -> e.Offer:
    """New rates for some lines of a submitted offer, such as after negotiating: a new submitted offer that names
    the one it revises, which stays as it was."""
    old = get(offer_id, lock=True)
    if old.status != e.SUBMITTED:
        raise Refused("boq_offer_not_submitted")
    if store().offers.revised(old.id) is not None:
        raise Refused("boq_offer_revised")
    version = versions.get(None, old.version_id)
    offer = e.Offer(id=new_id(), version_id=old.version_id, container_id=old.container_id,
                    subject_type=old.subject_type, subject_id=old.subject_id, status=e.SUBMITTED,
                    revision=old.revision + 1, revises=old.id, note=rules.text(note, "note", 4000),
                    created_at=now(), submitted_at=now())
    _price(offer, version, rules.revised_lines(version, old.lines, lines))
    store().offers.add(offer)
    return offer


def remove(offer_id: Any) -> None:
    """Take back a draft."""
    store().offers.remove(_draft(offer_id).id)


def compare(version_id: Any, offer_ids: list[Any]) -> tuple[e.Version, dict[str, Any]]:
    version = versions.get(None, version_id)
    keys = list(dict.fromkeys(as_uuid(x, "no_such_offer") for x in offer_ids))
    found = store().offers.many(keys)
    if len(found) != len(keys):
        raise Refused("no_such_offer")
    if any(o.version_id != version.id or o.status != e.SUBMITTED for o in found):
        raise Refused("boq_offers_other_version")
    return version, rules.compare(version, found)
