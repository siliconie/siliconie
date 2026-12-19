"""Files of tenders and bids, in storage. A tender's are kept by the buyer. A bid's are kept by the bidder (a person's
at the platform's root), so the buyer's staff cannot come across them before the opening."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected

LIMITS = (25, ["image/*", "application/pdf", "text/plain", "text/csv", "application/zip", "application/msword",
               "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.*"])


def home(place: UUID | None) -> UUID:
    if place is not None:
        return place
    root = containers.root()
    if root is None:
        raise Refused("no_such_place")
    return root.id


def upload(ctx: Context, place: UUID, purpose: str, name: str, content_type: str, size: int
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    with system_context(place) as there:
        return storage.start(there, name, content_type, size, purpose=purpose, person=ctx.actor.id, default=LIMITS)


def keep(ctx: Context, place: UUID, purpose: str, have: list[UUID], given: Any) -> list[UUID]:
    """The list as it should be. New files must be the caller's own uploads for this; those left out are deleted."""
    wanted = rules.ids(given, "documents", e.MAX_DOCUMENTS)
    with system_context(place) as there:
        for key in wanted:
            if key in have:
                continue
            found = storage.file(there, key)
            if found is None or found["purpose"] != purpose or found["created_by"] != ctx.actor.id:
                raise Rejected("documents", "tender_file_unknown")
            if found["status"] != "ready":
                storage.finish(there, key)
    drop(place, [key for key in have if key not in wanted])
    return wanted


def drop(place: UUID, files: list[UUID]) -> None:
    if files:
        with system_context(place) as there:
            for key in files:
                if storage.file(there, key) is not None:
                    storage.delete(there, key)


def links(place: UUID, files: list[UUID]) -> list[dict[str, Any]]:
    """Each with a short-lived link."""
    out: list[dict[str, Any]] = []
    if files:
        with system_context(place) as there:
            for key in files:
                found = storage.file(there, key)
                if found is not None and found["status"] == "ready":
                    out.append({"id": key, "name": found["name"], "content_type": found["content_type"],
                                "size": found["size"], **storage.link(there, key)})
    return out
