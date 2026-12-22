"""A contact as what cases are about, where cases is installed: a customer's complaint or a supplier's dispute.
When two contacts are merged, the cases of the one merged away move to the one kept."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.cases.interface import api as cases
from siliconie.cases.interface.subjects import Subject
from siliconie.kernel import Context, on, plugin

from ..application.ports import store
from ..domain import entities as e


def _contact(subject_id: Any) -> e.Contact | None:
    try:
        return store().contacts.get(UUID(str(subject_id)))
    except ValueError:
        return None


@plugin("contact_cases", default=True)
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
    cases.move_subject(e.CONTACT, event.merged, event.into)


PLUGINS = [Contacts]
LISTENERS = [merged]
