"""Kinds of actor, as types below ``actor``, and the hooks each supplies through the ``actor.kind`` contract.

A kind's plug-in names the type it serves; the base finds it the way a method is found, the kind's own first,
then its parent's, and so on up. A plug-in may subclass its parent kind's plug-in and call ``super()``.

    @plugin("device")
    class DeviceKind(ActorKind):
        type = "device"

        def can_sign_in(self) -> bool:
            return True

Every hook has a default, so a kind supplies only what it changes.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar
from uuid import UUID

from siliconie.kernel import Contract, Invalid, Mode, contract, plugin, types

from ..domain import rules
from ..domain.entities import Actor, Organisation
from ..domain.errors import Rejected
from .events import ActorCreated, OrganisationCreated, PersonCreated
from .ports import store

BASE = "actor"
HOOKS = "actor.kind"


@contract
class ActorKind(Contract):
    """What a kind of actor adds to the base. Each method is a hook the base calls, inside the same transaction
    as its own change."""

    name = HOOKS
    mode = Mode.ALL
    type: ClassVar[str] = ""

    def can_sign_in(self) -> bool:
        """Whether this kind proves itself directly (a person, a service), or only acts through people who act for
        it (an organisation)."""
        return False

    def on_create(self, ctx: Any, actor: Actor, data: Mapping[str, Any]) -> None:
        """Keep this kind's own part of a new actor, from ``data``. Refuse what it does not know."""
        for name in data:
            raise Rejected(name, "unknown_field")

    def created(self, actor: Actor) -> Any:
        """The event that says the actor was made: ``actor.created``, or a kind's own event extending it."""
        return ActorCreated(actor=actor.id, kind=actor.kind)

    def describe(self, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
        """This kind's part of how each actor is shown, by id. Only what anyone who may see the actor may see."""
        return {}

    def on_archive(self, ctx: Any, actor_id: UUID, archived: bool) -> None:
        """The actor was archived (``archived``) or restored."""

    def on_erase(self, ctx: Any, actor_id: UUID) -> None:
        """Erase this kind's personal data about the actor. The base keeps the id and blanks its own fields."""

    def personal_data(self, ctx: Any, actor_id: UUID) -> dict[str, Any]:
        """What this kind adds to the actor's personal-data export."""
        return {}


def kinds() -> list[str]:
    """The kinds of actor that can be made here: the concrete types below ``actor``."""
    return types.kinds(BASE)


def hook(kind: str) -> ActorKind:
    """The plug-in that serves a kind. Invalid for a kind that is not an installed, concrete type of actor."""
    if kind not in kinds():
        raise Invalid(fields={"kind": "invalid"})
    found = types.resolve(HOOKS, kind)
    if found is None:  # the kernel checks every concrete type has one, so this is a broken install
        raise LookupError(f"no plug-in of {HOOKS} serves {kind!r}")
    return found


# The kinds every platform has ---------------------------------------------------------------------------------

@plugin("person")
class PersonKind(ActorKind):
    """A human. Signs in; identity keeps how."""

    type = "person"

    def can_sign_in(self) -> bool:
        return True

    def created(self, actor: Actor) -> Any:
        return PersonCreated(actor=actor.id, kind=actor.kind)


@plugin("organisation")
class OrganisationKind(ActorKind):
    """A place or body acting as itself, such as a container. Never signs in: people act for it."""

    type = "organisation"

    def on_create(self, ctx: Any, actor: Actor, data: Mapping[str, Any]) -> None:
        rest = {k: v for k, v in data.items() if k not in ("represents_kind", "represents")}
        super().on_create(ctx, actor, rest)
        kind, represents = rules.check_represents(data.get("represents_kind", ""), data.get("represents", ""))
        store().organisations.add(Organisation(id=actor.id, represents_kind=kind, represents=represents))

    def created(self, actor: Actor) -> Any:
        org = store().organisations.get(actor.id)
        return OrganisationCreated(actor=actor.id, kind=actor.kind, represents_kind=org.represents_kind if org else "",
                                   represents=org.represents if org else "")

    def describe(self, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
        return {o.id: {"represents_kind": o.represents_kind or None, "represents": o.represents or None}
                for o in store().organisations.many(ids)}


@plugin("service")
class ServiceKind(ActorKind):
    """A machine account acting through API keys. Declared here until it has a package of its own; identity keeps
    its accounts and keys."""

    type = "service"

    def can_sign_in(self) -> bool:
        return True


PLUGINS = [PersonKind, OrganisationKind, ServiceKind]
