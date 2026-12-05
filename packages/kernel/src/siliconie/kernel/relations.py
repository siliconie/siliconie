"""Relations: what a person's relationship to a record lets them do.

A package declares, in its manifest, the relations its records can have and the permissions each relation
grants on that record:

    relations=[Relation("notes.note", "owner", ["notes.note.update", "notes.note.delete"]),
               Relation("notes.note", "collaborator", ["notes.note.update"])]

The kernel only keeps the declarations. Which person holds which relation to which record is stored by an
authorizer plug-in (siliconie-authority does this), which reads the declarations from here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import ConfigurationError

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_RESOURCE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


@dataclass(frozen=True)
class Relation:
    resource: str  # the record type, e.g. "notes.note"; it starts with the declaring package's name
    name: str  # e.g. "owner"
    permissions: tuple[str, ...] | list[str] = ()

    def __post_init__(self) -> None:
        if not _RESOURCE.match(self.resource):
            raise ConfigurationError(f"{self.resource!r} is not a valid resource name")
        if not _NAME.match(self.name):
            raise ConfigurationError(f"{self.name!r} is not a valid relation name")
        object.__setattr__(self, "permissions", tuple(self.permissions))


class Relations:
    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], set[str]] = {}

    def declare(self, relation: Relation) -> None:
        key = (relation.resource, relation.name)
        if key in self._grants:
            raise ConfigurationError(f"the relation {relation.name!r} on {relation.resource!r} is declared twice")
        self._grants[key] = set(relation.permissions)

    def grants(self, resource: str, name: str) -> frozenset[str]:
        """The permissions a relation grants on one record of this resource."""
        return frozenset(self._grants.get((resource, name), ()))

    def of(self, resource: str) -> dict[str, frozenset[str]]:
        """Every relation declared on a resource, with what it grants."""
        return {n: frozenset(p) for (r, n), p in sorted(self._grants.items()) if r == resource}

    def granting(self, permission: str) -> list[tuple[str, str]]:
        """The (resource, relation) pairs that grant a permission."""
        return [k for k, p in sorted(self._grants.items()) if permission in p]

    def resources(self) -> list[str]:
        return sorted({r for r, _ in self._grants})


relations = Relations()
