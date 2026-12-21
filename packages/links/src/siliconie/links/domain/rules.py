"""Links' rules, apart from any storage."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from .entities import MAX_ID, MAX_NOTE, MAX_TYPE, End, KindRules
from .errors import Refused, Rejected

_TYPE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_ID = re.compile(r"^[A-Za-z0-9_.:-]+$")


def end_type(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAX_TYPE or not _TYPE.match(text):
        raise Rejected(field, "links_bad_type")
    return text


def end_id(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAX_ID or not _ID.match(text):
        raise Rejected(field, "links_bad_id")
    return text


def note(value: object) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_NOTE:
        raise Rejected("note", "too_long")
    return text


def fits(kind: KindRules, source: End, target: End) -> None:
    """May this kind join these two?"""
    if source.key == target.key:
        raise Refused("links_to_itself")
    if kind.from_types and source.type not in kind.from_types:
        raise Rejected("from_type", "links_kind_not_from")
    if kind.to_types and target.type not in kind.to_types:
        raise Rejected("to_type", "links_kind_not_to")
    if kind.same_type and source.type != target.type:
        raise Rejected("to_type", "links_kind_same_type")


def duplicate(kind: KindRules, source: End, target: End, existing: Iterable[tuple[tuple[str, str], tuple[str, str]]]
              ) -> bool:
    """Is there such a link already? ``existing`` holds (from, to) of this kind's links that were not rejected."""
    pair = (source.key, target.key)
    turned = (target.key, source.key)
    return any(x == pair or (kind.symmetric and x == turned) for x in existing)


def circles(source: End, target: End, onward: Callable[[list[tuple[str, str]]], list[tuple[str, str]]],
            limit: int = 5000) -> bool:
    """Would a link from ``source`` to ``target`` close a circle? ``onward`` answers where links of the same kind go
    from the things given. Gives up, saying yes, past ``limit`` things: a chain that long is refused anyway."""
    seen = {target.key}
    edge = [target.key]
    while edge:
        if source.key in edge:
            return True
        edge = [x for x in onward(edge) if x not in seen]
        seen.update(edge)
        if len(seen) > limit:
            return True
    return False
