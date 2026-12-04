"""Versions and version ranges, for package requirements such as ``{"kernel": ">=0.1,<1"}``.

A version is numbers separated by dots, with an optional pre-release tail (``1.2.0``, ``0.1.0.dev0``, ``2.0rc1``).
A pre-release sorts before its release. A range is clauses joined by commas, each one of ``>= > <= < == !=``.
"""
from __future__ import annotations

import re

from .errors import ConfigurationError

_VERSION = re.compile(r"^(\d+(?:\.\d+)*)(?:[.\-]?((?:dev|a|b|rc|alpha|beta)\d*))?$")
_CLAUSE = re.compile(r"^(>=|<=|==|!=|>|<)\s*(\S+)$")


def parse(text: str) -> tuple[tuple[int, ...], int, str]:
    m = _VERSION.match(text.strip())
    if not m:
        raise ConfigurationError(f"{text!r} is not a version")
    numbers = tuple(int(n) for n in m.group(1).split("."))
    while len(numbers) > 1 and numbers[-1] == 0:  # 1.0.0 == 1.0 == 1
        numbers = numbers[:-1]
    tail = m.group(2) or ""
    return numbers, (0 if tail else 1), tail


def satisfies(version: str, spec: str) -> bool:
    v = parse(version)
    for clause in filter(None, (c.strip() for c in spec.split(","))):
        m = _CLAUSE.match(clause)
        if not m:
            raise ConfigurationError(f"{clause!r} is not a version clause such as '>=1.0'")
        op, other = m.group(1), parse(m.group(2))
        ok = {">=": v >= other, "<=": v <= other, ">": v > other, "<": v < other, "==": v == other,
              "!=": v != other}[op]
        if not ok:
            return False
    return True
