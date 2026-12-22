"""A card as what activities are about, where activities is installed: the calls and meetings of a deal."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.activities.interface.subjects import Subject
from siliconie.kernel import plugin

from ..application.ports import store
from ..domain import entities as e


def _card(subject_id: Any) -> e.Card | None:
    try:
        return store().cards.get(UUID(str(subject_id)))
    except ValueError:
        return None


@plugin("card_activities", default=True)
class Cards(Subject):
    type = e.CARD

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _card(subject_id)
        return found.container_id if found else None

    def title(self, ctx: Any, subject_id: str) -> str:
        found = _card(subject_id)
        return found.title if found else ""

    def link(self, ctx: Any, subject_id: str) -> str:
        found = _card(subject_id)
        return f"/pipelines/{found.pipeline_id}/cards/{subject_id}" if found else ""


PLUGINS = [Cards]
LISTENERS: list[Any] = []
