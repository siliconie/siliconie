"""Actor's events. Each carries the actor and its kind at the top level, so a listener of a base event never
needs to know a kind. A kind's own events extend the base's: a listener of ``actor.created`` hears
``actor.person.created`` too."""
from uuid import UUID

from siliconie.kernel import event


@event("actor.created")
class ActorCreated:
    actor: UUID
    kind: str


@event("actor.person.created", extends="actor.created")
class PersonCreated(ActorCreated):
    """A person's actor was made."""


@event("actor.organisation.created", extends="actor.created")
class OrganisationCreated(ActorCreated):
    """An organisation's actor was made, standing for ``represents_kind`` and ``represents`` when it does."""

    represents_kind: str
    represents: str


@event("actor.changed")
class ActorChanged:
    """How an actor is shown changed: ``fields`` names what, from display_name, handle, avatar and status."""

    actor: UUID
    kind: str
    fields: tuple[str, ...]


@event("actor.archived")
class ActorArchived:
    actor: UUID
    kind: str


@event("actor.restored")
class ActorRestored:
    actor: UUID
    kind: str


@event("actor.erased")
class ActorErased:
    """An actor's personal data was erased. Its id stays, so whatever points at it still resolves."""

    actor: UUID
    kind: str


ALL = [ActorCreated, PersonCreated, OrganisationCreated, ActorChanged, ActorArchived, ActorRestored, ActorErased]
