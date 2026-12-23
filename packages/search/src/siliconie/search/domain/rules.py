"""Words and ranking, free of storage."""
from __future__ import annotations

import re
from typing import Any

from . import entities as e
from .errors import Rejected

WORD = re.compile(r"[\w@.+-]{2,}", re.UNICODE)


def words(value: Any) -> list[str]:
    found = []
    for w in WORD.findall(str(value or "").lower()):
        if w not in found:
            found.append(w)
    if not found:
        raise Rejected("q", "search_words_needed")
    return found[:e.MOST_WORDS]


def rank(d: e.Document, terms: list[str]) -> int:
    title, rest = d.title.lower(), f"{d.snippet} {d.body}".lower()
    score = 0
    for t in terms:
        if title.startswith(t):
            score += 5
        elif t in title:
            score += 3
        elif t in rest:
            score += 1
    return score


def tidy(given: dict[str, Any]) -> dict[str, Any]:
    title = str(given.get("title") or "").strip()
    if not title:
        raise Rejected("title", "required")
    return {"title": title[:300], "snippet": str(given.get("snippet") or "")[:500],
            "body": str(given.get("body") or "")[:20000], "link": str(given.get("link") or "")[:500],
            "facts": dict(list((given.get("facts") or {}).items())[:12]), "public": bool(given.get("public")),
            "permission": str(given.get("permission") or "")[:120]}
