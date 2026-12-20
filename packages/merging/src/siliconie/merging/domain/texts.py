"""Merging a text changed on two sides, line by line; a paragraph is a line."""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

COMPARED = 1_000_000  # lines of one text times lines of the other, above which they are not matched line by line

Hunk = tuple[int, int, list[str]]  # lines from..to of the old text became these


@dataclass(frozen=True)
class Clash:
    """Lines both sides changed in their own way."""

    old: tuple[str, ...]
    target: tuple[str, ...]
    source: tuple[str, ...]


def _lines(text: str) -> list[str]:
    return text.split("\n") if text else []


def _hunks(old: list[str], new: list[str]) -> list[Hunk]:
    start = 0
    while start < min(len(old), len(new)) and old[start] == new[start]:
        start += 1
    end = 0
    while end < min(len(old), len(new)) - start and old[-1 - end] == new[-1 - end]:
        end += 1
    a, b = old[start:len(old) - end], new[start:len(new) - end]
    if not a and not b:
        return []
    if not a or not b or len(a) * len(b) > COMPARED:
        return [(start, start + len(a), b)]
    return [(start + i, start + j, b[k:m]) for op, i, j, k, m in SequenceMatcher(None, a, b).get_opcodes()
            if op != "equal"]


def _meet(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """Do two changes touch the same lines? Two insertions meet at the same spot, and an insertion meets a change
    around it, not beside it."""
    if a[0] == a[1] and b[0] == b[1]:
        return a[0] == b[0]
    if a[0] == a[1] or b[0] == b[1]:
        spot, around = (a[0], b) if a[0] == a[1] else (b[0], a)
        return around[0] < spot < around[1]
    return max(a[0], b[0]) < min(a[1], b[1])


def _side(old: list[str], hunks: list[Hunk], start: int, end: int) -> tuple[str, ...]:
    """What a side made of some old lines."""
    out, at = [], start
    for i, j, new in hunks:
        out += old[at:i] + new
        at = j
    return tuple(out + old[at:end])


def merge(old: str, target: str, source: str) -> list[str | Clash]:
    """The lines of the merged text, with a ``Clash`` where both sides changed the same ones differently."""
    base = _lines(old)
    mine, theirs = _hunks(base, _lines(target)), _hunks(base, _lines(source))
    out: list[str | Clash] = []
    at = 0
    while mine or theirs:
        # an insertion comes before a change that starts at the same line
        first = mine if not theirs or (mine and mine[0][:2] <= theirs[0][:2]) else theirs
        hunk = first.pop(0)
        start, end = hunk[0], hunk[1]
        groups = {id(mine): [], id(theirs): []}
        groups[id(first)].append(hunk)
        grew = True
        while grew:
            grew = False
            for side in (mine, theirs):
                if side and any(_meet(side[0][:2], h[:2]) for g in groups.values() for h in g):
                    hunk = side.pop(0)
                    groups[id(side)].append(hunk)
                    end, grew = max(end, hunk[1]), True
        out += base[at:start]
        a, b = groups[id(mine)], groups[id(theirs)]
        made, wanted = _side(base, a, start, end), _side(base, b, start, end)
        if a and b and made != wanted:
            out.append(Clash(tuple(base[start:end]), made, wanted))
        else:
            out += made if a else wanted
        at = end
    return out + base[at:]


def whole(parts: list[str | Clash], take: str = "target") -> str:
    """The text with every clash settled one way: ``target``, ``source``, ``both`` (the target's first) or ``old``."""
    out: list[str] = []
    for x in parts:
        if isinstance(x, str):
            out.append(x)
        elif take == "both":
            out += [*x.target, *x.source]
        else:
            out += getattr(x, take)
    return "\n".join(out)
