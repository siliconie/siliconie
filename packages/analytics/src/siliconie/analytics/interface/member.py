"""What a signed-in person decides: how much analytics may keep about them."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import people
from ..application.ports import refusals
from ..domain import entities as e

CONSENT = "analytics.consent"


@dataclass
class Nothing:
    pass


def _shape(level: str, chosen: bool) -> dict[str, Any]:
    return {"level": level, "chosen": chosen, "levels": list(e.CONSENTS)}


@query("analytics.consent.show", permission=CONSENT)
def consent_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    """How much analytics may keep about you: ``essential`` (only counts), ``analytics`` (a history under a
    pseudonymous key, never your name) or ``personalisation`` (that history also shapes what you are shown)."""
    from ..application.ports import store

    found = store().consents.get(ctx.actor.id)
    return _shape(found.level if found else people.default_level(ctx), found is not None)


@dataclass
class Choice:
    level: str


@command("analytics.consent.set", permission=CONSENT)
def consent_set(ctx: Context, data: Choice) -> dict[str, Any]:
    """Choose how much analytics may keep. Choosing ``essential`` also deletes the history kept so far."""
    with refusals():
        item = people.set_level(ctx, data.level)
    return _shape(item.level, True)


OPERATIONS = [consent_show, consent_set]
PERMISSIONS = [CONSENT]
