"""How results look to callers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def hit(d: e.Document, score: int) -> dict[str, Any]:
    return {"type": d.type, "id": d.source_id, "title": d.title, "snippet": d.snippet, "link": d.link,
            "facts": d.facts, "score": score}
