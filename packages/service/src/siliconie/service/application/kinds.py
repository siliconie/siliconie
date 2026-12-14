"""The ``service`` kind of actor: its hooks, which the actor base calls."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from siliconie.actor.interface.kinds import ActorKind

from ..domain.entities import SERVICE
from .ports import store


@plugin("service")
class ServiceKind(ActorKind):
    """A machine account of a place, acting through API keys."""

    type = SERVICE

    def can_sign_in(self) -> bool:
        return True

    def describe(self, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
        out = {}
        for actor_id in ids:
            found = store().accounts.get(actor_id)
            if found is not None:
                out[actor_id] = {"container": found.container_id}
        return out


PLUGINS = [ServiceKind]
