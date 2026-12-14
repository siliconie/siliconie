"""References the kernel passes around. The kernel never sees an actor's or a container's details: the identity
and container packages own those. It sees only these small, immutable references."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

# The kinds the kernel accepted before actor kinds became types. Kept for code that imports it; the kinds a
# platform accepts now come from siliconie.kernel.hierarchy: the kernel's own and the installed subtypes of
# ``actor`` (these, while no package declares ``actor``).
ACTOR_KINDS = frozenset({"person", "service", "agent", "system", "anonymous"})


@dataclass(frozen=True, slots=True)
class ActorRef:
    """Who acts: an installed kind of actor (such as a person, a service or a device), the system, or nobody
    (anonymous)."""

    id: UUID | None
    kind: str
    proof: str = ""  # how the actor was proved, such as "password" or "token"
    assurance: int = 0  # how strongly: 1 for one factor, 2 for two. Set by identity; the kernel only carries it

    def __post_init__(self) -> None:
        from .hierarchy import types

        if not types.is_actor_kind(self.kind):
            raise ValueError(f"unknown actor kind {self.kind!r}")
        if (self.id is None) != (self.kind == "anonymous"):
            raise ValueError("only the anonymous actor has no id")

    @property
    def anonymous(self) -> bool:
        return self.kind == "anonymous"

    @property
    def system(self) -> bool:
        return self.kind == "system"


ANONYMOUS = ActorRef(None, "anonymous")
SYSTEM = ActorRef(UUID("00000000-0000-7000-8000-000000000001"), "system", proof="kernel")
SYSTEM_CONTAINER = UUID(int=0)  # where maintenance code acts when it names no container


@dataclass(frozen=True, slots=True)
class ContainerRef:
    """Where it happens: a node in the container tree.

    ``path`` runs from the root to this container and ends with its own id. ``boundary`` is the nearest container
    on the path that isolates its data: this container itself, or one of its ancestors.
    """

    id: UUID
    kind: str
    path: tuple[UUID, ...]
    boundary: UUID
    active: bool = True

    def __post_init__(self) -> None:
        if not self.path or self.path[-1] != self.id:
            raise ValueError("a container's path ends with its own id")
        if self.boundary not in self.path:
            raise ValueError("a container's boundary is on its path")

    @property
    def root(self) -> UUID:
        return self.path[0]

    @property
    def is_root(self) -> bool:
        return len(self.path) == 1


@dataclass(frozen=True, slots=True)
class ResourceRef:
    """A record a command acts on: its type name (such as ``crm.contact``) and, when it exists already, its id."""

    type: str
    id: UUID | str | None = None
