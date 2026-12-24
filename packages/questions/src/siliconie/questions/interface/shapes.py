"""How questions and pools are shown to the people who write them."""
from __future__ import annotations

from typing import Any

from ..application import bank
from ..domain import entities as e


def question(q: e.Question) -> dict[str, Any]:
    return {"id": q.id, "kind": q.kind, "prompt": q.prompt, "options": q.options, "key": q.key, "points": q.points,
            "difficulty": q.difficulty, "tags": q.tags, "explanation": q.explanation, "media": q.media,
            "status": q.status, "created_at": q.created_at, "changed_at": q.changed_at}


def brief(q: e.Question) -> dict[str, Any]:
    return {"id": q.id, "kind": q.kind, "prompt": q.prompt[:200], "points": q.points, "difficulty": q.difficulty,
            "tags": q.tags, "status": q.status, "changed_at": q.changed_at}


def pool(p: e.Pool) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "description": p.description, "questions": p.questions, "tags": p.tags,
            "kinds": p.kinds, "lowest": p.lowest, "highest": p.highest, "size": len(bank.in_pool(p))}
