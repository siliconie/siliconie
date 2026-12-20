"""Licences, as far as copying goes. Short summaries of well-known terms, to apply and to explain; not legal advice."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from . import entities as e
from .errors import Rejected

OWN = "own"  # the owner's own terms, in the offer's note


@dataclass(frozen=True)
class Licence:
    key: str
    name: str
    url: str = ""
    change: bool = True  # others may build on it
    credit: bool = True  # and must name the authors
    alike: bool = False  # under the same licence
    trade: bool = True  # also to make money


def _cc(key: str, name: str, **terms: bool) -> Licence:
    return Licence(key, name, f"https://creativecommons.org/licenses/{key.removeprefix('cc-')}/4.0/", **terms)


LICENCES = {x.key: x for x in (
    Licence("reserved", "All rights reserved", change=False, trade=False),
    Licence("cc0", "CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/", credit=False),
    _cc("cc-by", "CC BY 4.0"),
    _cc("cc-by-sa", "CC BY-SA 4.0", alike=True),
    _cc("cc-by-nc", "CC BY-NC 4.0", trade=False),
    _cc("cc-by-nc-sa", "CC BY-NC-SA 4.0", alike=True, trade=False),
    _cc("cc-by-nd", "CC BY-ND 4.0", change=False),
    Licence(OWN, "The owner's own terms", trade=False),
)}


def known(key: str) -> Licence:
    if key not in LICENCES:
        raise Rejected("licence", "unknown")
    return LICENCES[key]


def offered(who: str, licence: str, note: str) -> None:
    """Can it be offered like this?"""
    if who not in (e.NOBODY, e.READERS, e.EVERYONE):
        raise Rejected("who", "unknown")
    terms = known(licence)
    if who != e.NOBODY and not terms.change:
        raise Rejected("licence", "forks_licence_forbids_changes")
    if licence == OWN and not note:
        raise Rejected("note", "required")


def allowed(licence: str, sources: Iterable[str]) -> None:
    """May work built on others, under these licences, have this one?"""
    mine = known(licence)
    for key in sources:
        theirs = LICENCES.get(key)
        if theirs is None or key == licence:
            continue
        if theirs.alike or (key == OWN and licence != "reserved"):
            raise Rejected("licence", "forks_licence_must_stay")
        if not theirs.trade and mine.trade:
            raise Rejected("licence", "forks_licence_no_trade")
