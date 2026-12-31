"""A person's own security choices, kept as personal settings (the kernel's ``kernel.settings.set_mine``):

- ``identity.two_step``: ask for a second step at every sign-in (``on``), never unless the interface needs it
  (``off``), or when the person linked an authenticator of their own (``enrolled``, the default);
- ``identity.lock``: when an app locks after the person leaves it; apps read and follow it;
- ``identity.stay``: how long a sign-in lasts, within the platform's session lifetime.

What an interface needs (``identity.assurance.minimum``) always wins: a person cannot choose fewer factors.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Forbidden, Invalid
from siliconie.kernel.settings import resolve

from ..domain.rules import STAY_CHOICES
from .ports import store

TWO_STEP, LOCK, STAY, ASKED = "identity.two_step", "identity.lock", "identity.stay", "identity.two_step_asked"


def _has_authenticator(person_id: UUID) -> bool:
    return store().credentials.get(person_id, "totp") is not None


def check_two_step(ctx: Any, value: Any) -> None:
    """Turning two-step on needs an authenticator linked; turning it down, while one is linked, needs a session
    that proved two factors."""
    person = ctx.actor.id
    linked = _has_authenticator(person)
    if value == "on" and not linked:
        raise Invalid(fields={"value": "needs_authenticator"})
    if value != "on" and linked and ctx.actor.assurance < 2:
        raise Forbidden(code="second_factor_required")


def wants_two_step(ctx: Any, person_id: UUID) -> bool | None:
    """True or False when the person chose; None to follow whether they linked an authenticator."""
    value = resolve(TWO_STEP, ctx.container, actor=person_id)
    return {"on": True, "off": False}.get(value)


def stay_seconds(ctx: Any, person_id: UUID) -> int | None:
    """How long the person wants a sign-in to last, or None for the platform's lifetime."""
    return STAY_CHOICES.get(resolve(STAY, ctx.container, actor=person_id))


def view(ctx: Any, person_id: UUID) -> dict[str, Any]:
    """The person's choices as they apply now, for their apps."""
    wants = wants_two_step(ctx, person_id)
    linked = _has_authenticator(person_id)
    found = store().people.get(person_id)
    return {"two_step": linked if wants is None else wants,
            "two_step_choice": resolve(TWO_STEP, ctx.container, actor=person_id),
            "authenticator": linked,
            "lock": resolve(LOCK, ctx.container, actor=person_id),
            "stay": resolve(STAY, ctx.container, actor=person_id),
            "asked": bool(resolve(ASKED, ctx.container, actor=person_id)),
            # PINs an app keeps on the device (an app or lock PIN) set before this are forgotten
            "pins_reset_at": found.pins_reset_at.isoformat() if found and found.pins_reset_at else None}
