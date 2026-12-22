"""Keeping a place's contacts: adding them, changing them, finding them, and putting together two that are one."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ContactArchived, ContactCreated, ContactMerged, ContactUpdated
from .ports import as_uuid, calling_code, now, store

FIELDS = ("name", "title", "organisation", "emails", "phones", "address", "website", "tags", "owner", "person",
          "note")


def get(ctx: Context, contact_id: Any) -> e.Contact:
    """One of this place's contacts. One merged away still reads, pointing at the one to use."""
    found = store().contacts.get(as_uuid(contact_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_contact")
    return found


def _locked(ctx: Context, contact_id: Any) -> e.Contact:
    get(ctx, contact_id)
    return store().contacts.locked(as_uuid(contact_id, "id"))


def _apply(ctx: Context, c: e.Contact, given: dict[str, Any]) -> None:
    """Set what was given, each checked."""
    code = calling_code(ctx)
    if "name" in given:
        c.name = rules.text(given["name"], "name", 200, needed=True)
    if "title" in given:
        c.title = rules.text(given["title"], "title", 120)
    if "emails" in given:
        c.emails = rules.emails(given["emails"])
    if "phones" in given:
        c.phones = rules.phones(given["phones"], code)
    if "address" in given:
        c.address = rules.text(given["address"], "address", 500)
    if "website" in given:
        c.website = rules.website(given["website"])
    if "tags" in given:
        c.tags = rules.tags(given["tags"])
    if "note" in given:
        c.note = str(given["note"] or "").strip()
        if len(c.note) > 5000:
            raise Rejected("note", "too_long")
    if "organisation" in given:
        c.organisation_id = as_uuid(given["organisation"], "organisation")
        organisation = store().contacts.get(c.organisation_id) if c.organisation_id else None
        if c.organisation_id and organisation is None:
            raise Rejected("organisation", "no_such_organisation")
        rules.works_for(c, organisation)
    if "owner" in given:
        c.owner_id = as_uuid(given["owner"], "owner")
        if c.owner_id and not containers.is_member(c.owner_id, ctx.container.id, through_ancestors=True):
            raise Rejected("owner", "owner_not_a_member")
    if "person" in given:
        c.person_id = as_uuid(given["person"], "person")
        if c.person_id:
            if c.kind != e.PERSON or identity.actor(c.person_id) is None:
                raise Rejected("person", "no_such_person")
            taken = [x for x in store().contacts.matching(ctx.container.id, person=c.person_id) if x.id != c.id]
            if taken:
                raise Refused("contact_person_linked")


def duplicates(ctx: Context, c: e.Contact) -> list[e.Contact]:
    """Others here that may be the same: sharing an email address, a phone number, the account or the name."""
    found = store().contacts.matching(ctx.container.id, emails=c.emails, phones=c.phones, name=c.name,
                                      person=c.person_id)
    return [x for x in found if x.id != c.id]


def create(ctx: Context, kind: Any, given: dict[str, Any]) -> e.Contact:
    c = e.Contact(id=new_id(), container_id=ctx.container.id, kind=rules.kind(kind), name="",
                  created_by=ctx.actor.id, created_at=now(), updated_at=now())
    _apply(ctx, c, {"name": "", **given})
    store().contacts.add(c)
    ctx.emit(ContactCreated(contact=c.id, container=c.container_id, kind=c.kind))
    return c


def change(ctx: Context, contact_id: Any, given: dict[str, Any]) -> e.Contact:
    c = _locked(ctx, contact_id)
    rules.may_change(c)
    _apply(ctx, c, given)
    c.updated_at = now()
    store().contacts.save(c)
    ctx.emit(ContactUpdated(contact=c.id, container=c.container_id))
    return c


def archive(ctx: Context, contact_id: Any, archived: bool) -> e.Contact:
    """Out of the list, but still read where other packages name it. People keep working for an archived
    organisation."""
    c = _locked(ctx, contact_id)
    rules.may_change(c)
    if c.archived != archived:
        c.archived, c.updated_at = archived, now()
        store().contacts.save(c)
        ctx.emit(ContactArchived(contact=c.id, container=c.container_id, archived=archived))
    return c


def merge(ctx: Context, keep_id: Any, drop_id: Any) -> e.Contact:
    """``drop`` is ``keep``: its addresses, tags and people come over, and it points at ``keep`` from now on."""
    first, second = sorted([as_uuid(keep_id, "keep") or new_id(), as_uuid(drop_id, "drop") or new_id()], key=str)
    held = {first: _locked(ctx, first), second: _locked(ctx, second)}
    keep, drop = held[as_uuid(keep_id, "keep")], held[as_uuid(drop_id, "drop")]
    rules.merge(keep, drop)
    keep.updated_at = drop.updated_at = now()
    store().contacts.save(drop)
    store().contacts.save(keep)
    for person in store().contacts.people_of(drop.id):
        person.organisation_id, person.updated_at = keep.id, now()
        store().contacts.save(person)
    ctx.emit(ContactMerged(merged=drop.id, into=keep.id, container=keep.container_id))
    return keep


def listed(ctx: Context, after: str | None, limit: int, **filters: Any) -> list[e.Contact]:
    text = rules.text(filters.pop("text", ""), "text", 100).lower()
    if filters.get("kind"):
        rules.kind(filters["kind"])
    tag = " ".join(str(filters.pop("tag", "") or "").lower().split())
    return store().contacts.page(ctx.container.id, after, limit, text=text, tag=tag,
                                 organisation=as_uuid(filters.get("organisation"), "organisation"),
                                 owner=as_uuid(filters.get("owner"), "owner"), kind=filters.get("kind") or "",
                                 archived=bool(filters.get("archived")))


def current(c: e.Contact) -> e.Contact:
    """The contact to use: following merges."""
    seen = set()
    while c.merged_into_id is not None and c.id not in seen:
        seen.add(c.id)
        nxt = store().contacts.get(c.merged_into_id)
        if nxt is None:
            break
        c = nxt
    return c
