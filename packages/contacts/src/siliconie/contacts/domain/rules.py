"""Contacts' rules, apart from any storage."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

MOST_ADDRESSES, MOST_TAGS = 5, 20
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_PHONE = re.compile(r"^\+?[0-9]{6,15}$")
_TAG = re.compile(r"^[a-z0-9][a-z0-9 _-]{0,39}$")
_WEB = re.compile(r"^https?://[^\s]{3,300}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_contact_kind")
    return value


def emails(values: Iterable[Any]) -> list[str]:
    out: list[str] = []
    for raw in values or []:
        found = str(raw or "").strip().lower()
        if not found:
            continue
        if len(found) > 320 or not _EMAIL.match(found):
            raise Rejected("emails", "invalid_email")
        if found not in out:
            out.append(found)
    if len(out) > MOST_ADDRESSES:
        raise Rejected("emails", "too_many")
    return out


def phone(raw: Any, calling_code: str = "") -> str:
    """+255712345678 for "+255 712 345 678", "255712345678" or, with ``calling_code`` 255, "0712 345 678"."""
    found = re.sub(r"[\s\-().]", "", str(raw or ""))
    if found.startswith("00"):
        found = "+" + found[2:]
    elif found.startswith("0"):
        if not calling_code.isdigit():
            raise Rejected("phones", "invalid_phone")  # a local number, and no country to put it in
        found = "+" + calling_code + found[1:]
    elif found.isdigit() and len(found) > 9:
        found = "+" + found
    if not _PHONE.match(found):
        raise Rejected("phones", "invalid_phone")
    return found


def phones(values: Iterable[Any], calling_code: str = "") -> list[str]:
    out: list[str] = []
    for raw in values or []:
        if not str(raw or "").strip():
            continue
        found = phone(raw, calling_code)
        if found not in out:
            out.append(found)
    if len(out) > MOST_ADDRESSES:
        raise Rejected("phones", "too_many")
    return out


def tags(values: Iterable[Any]) -> list[str]:
    out: list[str] = []
    for raw in values or []:
        found = " ".join(str(raw or "").lower().split())
        if not found:
            continue
        if not _TAG.match(found):
            raise Rejected("tags", "invalid_tag")
        if found not in out:
            out.append(found)
    if len(out) > MOST_TAGS:
        raise Rejected("tags", "too_many")
    return out


def website(value: Any) -> str:
    found = str(value or "").strip()
    if found and not _WEB.match(found):
        raise Rejected("website", "invalid_website")
    return found


def works_for(person: e.Contact, organisation: e.Contact | None) -> None:
    """Only a person works for an organisation, one kept in the same place and still in use."""
    if organisation is None:
        return
    if person.kind != e.PERSON:
        raise Rejected("organisation", "only_people_work_for_one")
    if organisation.kind != e.ORGANISATION or organisation.container_id != person.container_id:
        raise Rejected("organisation", "no_such_organisation")
    if organisation.archived:
        raise Refused("contact_archived")


def may_change(c: e.Contact) -> None:
    if c.merged_into_id is not None:
        raise Refused("contact_merged")


def merge(keep: e.Contact, drop: e.Contact) -> None:
    """``drop`` turned out to be ``keep``: what it knew is added to ``keep``, and it points there from now on."""
    if keep.id == drop.id:
        raise Refused("contact_same")
    if keep.container_id != drop.container_id:
        raise Refused("no_such_contact")
    if keep.kind != drop.kind:
        raise Refused("contact_kinds_differ")
    may_change(keep)
    may_change(drop)
    keep.emails = list(dict.fromkeys([*keep.emails, *drop.emails]))[:MOST_ADDRESSES]
    keep.phones = list(dict.fromkeys([*keep.phones, *drop.phones]))[:MOST_ADDRESSES]
    keep.tags = list(dict.fromkeys([*keep.tags, *drop.tags]))[:MOST_TAGS]
    for name in ("title", "address", "website", "note"):
        if not getattr(keep, name) and getattr(drop, name):
            setattr(keep, name, getattr(drop, name))
    keep.organisation_id = keep.organisation_id or drop.organisation_id
    keep.owner_id = keep.owner_id or drop.owner_id
    keep.person_id = keep.person_id or drop.person_id
    keep.archived = False
    drop.archived, drop.merged_into_id = True, keep.id
    drop.person_id = None  # one account is linked to one contact
