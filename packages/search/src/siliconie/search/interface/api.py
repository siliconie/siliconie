"""For other packages: keep the index up to date as things change.

    from siliconie.search.interface import api as search

    search.put(place, "contacts.contact", contact.id, title="Asha Mussa", snippet="Supplier, Arusha",
               body="asha@example.com +255 7...", link=f"/contacts/{contact.id}", permission="contacts.read")
    search.remove("contacts.contact", contact.id)
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import indexing
from ..application.ports import Found, Source, refusals

__all__ = ["Found", "Source", "put", "remove"]


def put(place: UUID, type_: str, source_id: Any, *, title: str, snippet: str = "", body: str = "", link: str = "",
        facts: dict[str, Any] | None = None, public: bool = False, permission: str = "") -> None:
    with refusals():
        indexing.put(place, type_, source_id, {"title": title, "snippet": snippet, "body": body, "link": link,
                                                "facts": facts or {}, "public": public, "permission": permission})


def remove(type_: str, source_id: Any) -> int:
    return indexing.remove(type_, source_id)
