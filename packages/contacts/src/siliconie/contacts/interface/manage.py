"""A place's contacts, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import contacts
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "contacts.read", "contacts.manage"
PERMISSIONS = [READ, WRITE]


def _given(data: Any) -> dict[str, Any]:
    """What was said; the rest stays."""
    return {f.name: v for f in fields(data) if f.name not in ("id", "kind") and (v := getattr(data, f.name)) is not None}


@dataclass
class ContactFilter(Page):
    text: str = ""  # part of a name, email address or phone number
    kind: str = ""  # person or organisation
    tag: str = ""
    organisation: UUID | None = None  # people who work for it
    owner: UUID | None = None
    archived: bool = False


@query("contacts.contact.list", permission=READ, audiences=MANAGE)
def contact_list(ctx: Context, data: ContactFilter) -> dict[str, Any]:
    """This place's contacts, oldest first. Merged ones are left out."""
    with refusals():
        out = page_of(ctx, lambda after, limit: contacts.listed(
            ctx, after, limit, text=data.text, kind=data.kind, tag=data.tag, organisation=data.organisation,
            owner=data.owner, archived=data.archived), data, lambda c: c)
    return {**out, "items": shapes.many(out["items"])}


@dataclass
class One:
    id: UUID


@query("contacts.contact.show", permission=READ, audiences=MANAGE)
def contact_show(ctx: Context, data: One) -> dict[str, Any]:
    """One contact, the people who work for it, and others here that may be the same."""
    with refusals():
        c = contacts.get(ctx, data.id)
    people = store().contacts.people_of(c.id) if c.kind == "organisation" else []
    return {**shapes.many([c])[0], "people": [shapes.short(p) for p in people if p.merged_into_id is None],
            "duplicates": [shapes.short(d) for d in contacts.duplicates(ctx, c)] if c.merged_into_id is None else []}


@dataclass
class Details:
    name: str | None = None
    title: str | None = None
    organisation: UUID | None = None
    emails: list[str] | None = None
    phones: list[str] | None = None  # 0712 345 678 takes the place's calling code
    address: str | None = None
    website: str | None = None
    tags: list[str] | None = None
    owner: UUID | None = None  # the member who looks after them
    person: UUID | None = None  # their account, if they have one
    note: str | None = None


@dataclass
class CreateContact(Details):
    kind: str = "person"  # person or organisation


@command("contacts.contact.create", permission=WRITE, audiences=MANAGE)
def contact_create(ctx: Context, data: CreateContact) -> dict[str, Any]:
    """Add a contact. The answer names others here that may be the same, to merge them if so."""
    with refusals():
        c = contacts.create(ctx, data.kind, _given(data))
    return {**shapes.many([c])[0], "duplicates": [shapes.short(d) for d in contacts.duplicates(ctx, c)]}


@dataclass(kw_only=True)
class UpdateContact(Details):
    id: UUID


@command("contacts.contact.update", permission=WRITE, audiences=MANAGE)
def contact_update(ctx: Context, data: UpdateContact) -> dict[str, Any]:
    """Change what was given; the rest stays. A list given replaces the one kept."""
    with refusals():
        return shapes.many([contacts.change(ctx, data.id, _given(data))])[0]


@dataclass
class Archive:
    id: UUID
    archived: bool = True  # False: in use again


@command("contacts.contact.archive", permission=WRITE, audiences=MANAGE)
def contact_archive(ctx: Context, data: Archive) -> dict[str, Any]:
    """Take a contact out of the list, or back. Nothing about them is deleted."""
    with refusals():
        return shapes.many([contacts.archive(ctx, data.id, data.archived)])[0]


@dataclass
class Merge:
    keep: UUID
    drop: UUID  # the same contact, kept twice


@command("contacts.contact.merge", permission=WRITE, audiences=MANAGE)
def contact_merge(ctx: Context, data: Merge) -> dict[str, Any]:
    """Put two contacts that are one together. ``drop``'s addresses, tags and people come to ``keep``; ``drop``
    is archived and points at ``keep`` from then on, and other packages are told to do the same."""
    with refusals():
        return shapes.many([contacts.merge(ctx, data.keep, data.drop)])[0]


@query("contacts.tag.list", permission=READ, audiences=MANAGE)
def tag_list(ctx: Context) -> dict[str, Any]:
    """The tags in use here, with how many contacts have each."""
    return {"items": [{"tag": k, "count": v} for k, v in store().contacts.tags(ctx.container.id).items()]}


OPERATIONS = [contact_list, contact_show, contact_create, contact_update, contact_archive, contact_merge, tag_list]
