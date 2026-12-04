"""Security notices: a short message to a person when something changes how their account is reached, so they
notice when it was not them. Sent by listeners after the change commits, to the person's oldest verified email
address (or phone number), in their language. They carry no codes or secrets.

Which notices go out is the setting ``identity.notices``. Listeners run at least once, so in rare cases a notice
may come twice.
"""
from __future__ import annotations

import dataclasses
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Address, ConfigurationError, on
from siliconie.kernel.delivery import channel_for, send

from ..domain.entities import EMAIL
from ..domain.identifiers import channel
from .events import CredentialChanged, IdentifierVerified, PersonalTokenIssued, SignedIn
from .ports import now, store

KINDS = ["new_device", "credentials", "identifiers", "tokens"]
REMEMBER_DEVICES = timedelta(days=90)


def _wanted(ctx: Any, kind: str) -> bool:
    return kind in (ctx.settings("identity.notices") or [])


def notify(ctx: Any, person_id: UUID, template: str, data: dict[str, Any], *, skip: UUID | None = None) -> bool:
    """Send a notice to the person's oldest verified email address, else phone number. False when there is
    nowhere to send it."""
    s = store()
    person = s.people.get(person_id)
    if person is None or not person.active:
        return False
    found = [i for i in s.identifiers.of(person_id, verified=True) if i.id != skip]
    found.sort(key=lambda i: (i.kind != EMAIL, i.created_at))
    for ident in found:
        try:
            channel_for(channel(ident.kind))
        except ConfigurationError:
            continue
        send(dataclasses.replace(ctx, locale=person.locale or "en"), Address(channel(ident.kind), ident.value),
             template, data)
        return True
    return False


def _when(at: Any) -> str:
    return at.strftime("%Y-%m-%d %H:%M UTC")


@on("identity.person.signed_in")
def new_device(ctx: Any, e: SignedIn) -> None:
    """A sign-in from a device this person has not used lately. Their first sign-in is not news."""
    if not _wanted(ctx, "new_device"):
        return
    s = store()
    session = s.sessions.get(e.session, e.person)
    if session is None:
        return
    since = now() - REMEMBER_DEVICES
    if not s.sessions.seen(e.person, since=since, other_than=session.id):
        return
    if s.sessions.seen(e.person, since=since, other_than=session.id, device=session.device):
        return
    notify(ctx, e.person, "identity.notice.new_device",
           {"device": session.device or "an unknown device", "address": session.address or "an unknown address",
            "when": _when(session.created_at)})


@on("identity.credential.changed")
def credentials(ctx: Any, e: CredentialChanged) -> None:
    if _wanted(ctx, "credentials"):
        notify(ctx, e.person, "identity.notice.credentials", {"method": e.method, "change": e.change,
                                                              "when": _when(now())})


@on("identity.identifier.verified")
def identifiers(ctx: Any, e: IdentifierVerified) -> None:
    """Tell the person's other addresses; a new person's first address is not news."""
    if _wanted(ctx, "identifiers"):
        notify(ctx, e.person, "identity.notice.identifier", {"kind": e.kind, "when": _when(now())},
               skip=e.identifier)


@on("identity.personal_token.issued")
def tokens(ctx: Any, e: PersonalTokenIssued) -> None:
    if _wanted(ctx, "tokens"):
        notify(ctx, e.person, "identity.notice.token", {"when": _when(now())})


LISTENERS = [new_device, credentials, identifiers, tokens]
