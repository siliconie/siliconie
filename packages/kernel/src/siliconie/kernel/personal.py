"""Personal data. A package that stores data about a person declares how to export it and how to erase it, so the
kernel can answer a person's request to see or remove their data in one place.

    def export_notes(ctx, person):
        return [{"id": n.id, "title": n.title} for n in Note.with_deleted.filter(created_by=person)]

    def erase_notes(ctx, person):
        n, _ = Note.with_deleted.filter(created_by=person).delete()  # a query-set delete removes for good
        return n

    manifest = Manifest(..., personal_data=[PersonalData("notes.notes", export_notes, erase_notes)])

Both run inside one container, through the operations ``kernel.personal_data.export`` and
``kernel.personal_data.erase``. Erasing removes records for good, including soft-deleted ones. Audit entries keep
the person's id, which is not itself personal data in the audit log; packages must not put names or contact
details into audit notes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from uuid import UUID

from .errors import ConfigurationError


@dataclass(frozen=True)
class PersonalData:
    name: str
    export: Callable[[Any, UUID], Any]
    erase: Callable[[Any, UUID], int]
    description: str = ""


class PersonalDataRegistry:
    def __init__(self) -> None:
        self._by_name: dict[str, PersonalData] = {}

    def declare(self, item: PersonalData) -> None:
        known = self._by_name.get(item.name)
        if known is not None and known is not item:
            raise ConfigurationError(f"two packages declare the personal data {item.name!r}")
        self._by_name[item.name] = item

    def all(self) -> list[PersonalData]:
        return [self._by_name[k] for k in sorted(self._by_name)]


personal_data = PersonalDataRegistry()
