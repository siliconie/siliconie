"""Whose script it is, when the exam number was written by hand. What a reader makes of handwriting is often close but
not exact: "CA-8ZS-002" for "CA-BCS-002". An exam's numbers share a beginning, so that part is matched loosely, and the
part that tells one candidate from another strictly. When two could be meant, nobody is."""
from __future__ import annotations

import re
from collections.abc import Sequence
from difflib import SequenceMatcher
from os.path import commonprefix
from typing import Protocol, TypeVar


class Numbered(Protocol):
    exam_number: str


C = TypeVar("C", bound=Numbered)

LOOK_ALIKE = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"})
ALIKE = 0.6  # how much of the beginning must agree


def plain(value: str | None) -> str:
    """Capital letters and digits only."""
    return re.sub(r"[^0-9A-Z]", "", (value or "").upper())


def folded(value: str | None) -> str:
    """With the characters handwriting confuses made the same."""
    return plain(value).translate(LOOK_ALIKE)


def beginning(numbers: Sequence[str]) -> str:
    """What the numbers have in common, without the running number's first digits."""
    return re.sub(r"\d+$", "", commonprefix([n.strip() for n in numbers if n.strip()]))


def same(number: str, people: Sequence[C]) -> C | None:
    """The one with this number, whatever its capitals, spaces and dashes."""
    exact = [c for c in people if c.exam_number == number.strip()]
    found = exact or [c for c in people if plain(number) and plain(c.exam_number) == plain(number)]
    return found[0] if len(found) == 1 else None


def closest(number: str, people: Sequence[C], prefix: str = "") -> C | None:
    """The one candidate a number read from handwriting belongs to, or None for a person to settle."""
    if not plain(number) or not people:
        return None
    if any(plain(c.exam_number) == plain(number) for c in people):
        return same(number, people)
    start = plain(prefix) or plain(beginning([c.exam_number for c in people]))
    read, found = folded(number), []
    for c in people:
        own = plain(c.exam_number)
        if folded(own) == read:
            found.append(c)
            continue
        tail = folded(own[len(start):]) if start and own.startswith(start) else ""
        if not tail or not read.endswith(tail):
            continue
        head = read[:len(read) - len(tail)]
        # a longer beginning means digits before the tail: "...12" is not candidate 2
        if len(head) <= len(start) and SequenceMatcher(None, head, folded(start)).ratio() >= ALIKE:
            found.append(c)
    return found[0] if len(found) == 1 else None


def looks(numbers: Sequence[str], prefix: str = "", mask: str = "") -> str:
    """How this exam's numbers look, told to whoever reads them; empty when nothing useful is known. No candidate's own
    number is given."""
    known = [n.strip() for n in numbers if n.strip()]
    start, mask = prefix.strip() or beginning(known), mask.strip()
    if len(plain(start)) < 2:
        return ""
    tails = {len(n) - len(start) for n in known if n.startswith(start)}
    if mask:
        rest = f"{len(mask)} digits" if set(mask) == {"#"} else \
            f'the pattern "{mask}" (# is a digit, A a letter, anything else as shown)'
    else:
        rest = f"{tails.pop()} characters" if len(tails) == 1 else "the candidate's own part"
    return (f'This exam\'s numbers start with "{start}", then {rest}. Handwritten letters can look like digits (B 8, S 5, '
            "O 0, I 1, Z 2). Read the candidate's own part with care: never guess a character you can't see.")
