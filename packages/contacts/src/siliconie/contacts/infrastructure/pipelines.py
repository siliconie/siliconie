"""A contact as what pipeline cards are about, where pipelines is installed: their deals, or them as a lead.
When two contacts are merged, the cards of the one merged away move to the one kept."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.pipelines.interface import api as pipelines
from siliconie.pipelines.interface.subjects import Subject
from siliconie.kernel import Context, on, plugin

from ..application.ports import store
from ..domain import entities as e


def _contact(subject_id: Any) -> e.Contact | None:
    try:
        return store().contacts.get(UUID(str(subject_id)))
    except ValueError:
        return None


@plugin("contact_pipelines", default=True)
class Contacts(Subject):
    type = e.CONTACT

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _contact(subject_id)
        return found.container_id if found and found.merged_into_id is None else None

    def title(self, ctx: Any, subject_id: str) -> str:
        found = _contact(subject_id)
        return found.name if found else ""

    def link(self, ctx: Any, subject_id: str) -> str:
        return f"/contacts/{subject_id}"


@on("contacts.contact.merged")
def merged(ctx: Context, event: Any) -> None:
    pipelines.move_subject(e.CONTACT, event.merged, event.into)


PLUGINS = [Contacts]
LISTENERS = [merged]
