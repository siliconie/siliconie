"""Inviting a person by email: they are created if needed, and sent a one-time sign-in code."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Invalid
from siliconie.kernel.delivery import send

from ..domain.codes import new_code
from ..domain.entities import EMAIL
from . import challenges
from .identifiers import parse
from .ports import now, store
from .signin import register


def invite(ctx: Any, email: str, name: str = "") -> tuple[UUID, bool, UUID]:
    """``(person, created, challenge)``. The code goes only to the address; it is never returned."""
    kind, value = parse(email)
    if kind != EMAIL:
        raise Invalid(fields={"identifier": "identifier_expected"})
    s = store()
    ident = s.identifiers.find(value)
    if ident is None:
        person, ident = register(ctx, kind, value, name)
        created = True
    else:
        person, created = s.people.get(ident.person_id), False
        if not ident.verified:
            ident.verified_at = now()
            s.identifiers.save(ident)
    ch = challenges.new(ctx, "sign_in", "email_code", person=person.id, identifier=ident.id)
    code = new_code()
    challenges.set_code(ch, code)
    minutes = int(ctx.settings("identity.code.lifetime")) // 60
    send(ctx, Address("email", value), "identity.invite", {"code": code, "minutes": minutes}, sensitive=True)
    return person.id, created, ch.id
