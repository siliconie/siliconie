"""For other packages: a thing's totals.

    from siliconie.ratings.interface import api as ratings

    ratings.stats("commerce.item", item_id)   # {"count", "average", "stars", "criteria", "with_words"}
"""
from __future__ import annotations

from typing import Any

from ..application.ports import About, Subject, store
from ..domain import rules

__all__ = ["About", "Subject", "stats"]


def stats(type_: str, subject: Any) -> dict[str, Any]:
    return rules.stats(store().ratings.of_subject(type_, str(subject)))
