"""Who may copy a repository, and reaching one in another place."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from siliconie.kernel import Context, NotFound, allowed, registry

from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain import licences
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store

READ_THERE = "versions.read"


@dataclass
class Original:
    """A repository to copy from. ``there`` is the person, in its place."""

    there: Context
    repository: dict[str, Any]
    offer: e.Offer
    here: bool  # in the caller's own place


def offer_of(ctx: Context, repository_id: Any) -> e.Offer:
    """The offer of a repository of this place; the usual one, to nobody, where none was made."""
    repo = versions.repository(ctx, repository_id)
    return store().offers.get(repo["id"]) or e.Offer(repo["id"], ctx.container.id)


def set_offer(ctx: Context, repository_id: Any, *, who: str, licence: str, note: str = "", attribution: str = "",
              returns: bool = True) -> e.Offer:
    """A copy made from another place keeps to the terms of what it was copied from."""
    repo = versions.repository(ctx, repository_id)
    note, attribution = _text(note, "note", e.MAX_NOTE), _text(attribution, "attribution", e.MAX_ATTRIBUTION)
    licences.offered(who, licence, note)
    fork = store().forks.get(repo["id"])
    if fork is not None:
        licences.allowed(licence, bound(fork.credits))
    made = e.Offer(repo["id"], ctx.container.id, who, licence, note, attribution, returns, ctx.actor.id, now())
    store().offers.put(made)
    return made


def bound(credits: list[dict[str, Any]]) -> list[str]:
    """The licences the sources of a copy were taken under. Copying inside one place needs none."""
    return [x["licence"] for x in credits if x["bound"]]


def _text(value: str, field: str, most: int) -> str:
    value = value.strip()
    if "\x00" in value:
        raise Rejected(field, "text_expected")
    if len(value) > most:
        raise Rejected(field, "too_long")
    return value


def reach(ctx: Context, repository_id: Any) -> Original:
    """A repository of this place, or one of another that the person may copy. One they may not is answered like one
    that does not exist."""
    key = as_uuid(repository_id, "no_such_original")
    offer = store().offers.get(key)
    if offer is None or offer.container_id == ctx.container.id:
        try:
            repo = versions.repository(ctx, key)
        except NotFound:
            raise Refused("no_such_original") from None
        return Original(ctx, repo, offer or e.Offer(key, ctx.container.id), True)
    place = registry.one("kernel.container_directory").resolve(offer.container_id)
    if place is None or not place.active or offer.who == e.NOBODY:
        raise Refused("no_such_original")
    there = replace(ctx, container=place)
    if offer.who == e.READERS and not allowed(there, READ_THERE):
        raise Refused("no_such_original")
    try:
        return Original(there, versions.repository(there, key), offer, False)
    except NotFound:
        raise Refused("no_such_original") from None
