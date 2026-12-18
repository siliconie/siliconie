"""Audiences and roles. An audience groups operations by who they are for, so each group of users gets its own
interface: platform administration, container administration, members, and any audience a package adds later.

    Audience("partner", label="Partners", scope=CONTAINER)

    @command("billing.invoice.issue", permission="billing.invoice.issue", audiences=["manage"])

An audience never grants anything: the authorizers still decide every call. A request made through one
audience's interface (``Request.audience``) can call only that audience's operations, plus operations that name
no audience, which belong to every interface.

Packages also suggest roles for an audience, as bundles of their own permissions. The authority package combines
the suggestions of every package into ready-made roles; containers can define more.

    Role("owner", audience="manage", permissions=["billing.invoice.issue", "billing.invoice.read"])
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from .errors import ConfigurationError

ROOT: Literal["root"] = "root"  # only at the root of the container tree: the platform itself
CONTAINER: Literal["container"] = "container"  # in any container

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class Audience:
    name: str
    label: str = ""
    scope: Literal["root", "container"] = CONTAINER
    description: str = ""

    def __post_init__(self) -> None:
        if not _NAME.match(self.name):
            raise ConfigurationError(f"{self.name!r} is not a valid audience name")
        if self.scope not in (ROOT, CONTAINER):
            raise ConfigurationError(f"audience {self.name}: scope is 'root' or 'container'")


# The kernel's three audiences. Packages may add more.
PLATFORM = Audience("platform", "Platform administration", ROOT,
                    "People who run the platform: super administrators, moderators, support.")
MANAGE = Audience("manage", "Administration", CONTAINER,
                  "People who run a container: owners, managers.")
MEMBER = Audience("member", "Members", CONTAINER, "People who belong to a container and use it.")


@dataclass(frozen=True)
class Role:
    """A suggested bundle of permissions for an audience. Suggestions with the same audience and name, from
    different packages, are combined."""

    name: str
    audience: str
    permissions: tuple[str, ...] | list[str] = ()
    label: str = ""
    crosses: bool = False  # a root-scoped role that may act inside places, while its holder opens access to one

    def __post_init__(self) -> None:
        if not _NAME.match(self.name):
            raise ConfigurationError(f"{self.name!r} is not a valid role name")


@dataclass
class CombinedRole:
    name: str
    audience: str
    label: str
    permissions: set[str] = field(default_factory=set)
    packages: set[str] = field(default_factory=set)
    crosses: bool = False


class Audiences:
    def __init__(self) -> None:
        self._by_name: dict[str, Audience] = {}
        self._roles: dict[tuple[str, str], CombinedRole] = {}

    def declare(self, audience: Audience) -> None:
        known = self._by_name.get(audience.name)
        if known is not None and known != audience:
            raise ConfigurationError(f"two packages declare the audience {audience.name!r} differently")
        self._by_name[audience.name] = audience

    def get(self, name: str) -> Audience | None:
        return self._by_name.get(name)

    def all(self) -> list[Audience]:
        return [self._by_name[k] for k in sorted(self._by_name)]

    def suggest(self, package: str, role: Role) -> None:
        combined = self._roles.setdefault((role.audience, role.name),
                                          CombinedRole(role.name, role.audience, role.label or role.name))
        combined.permissions.update(role.permissions)
        combined.packages.add(package)
        combined.crosses = combined.crosses or role.crosses
        if role.label and combined.label == role.name:
            combined.label = role.label

    def roles(self, audience: str | None = None) -> list[CombinedRole]:
        return [r for k, r in sorted(self._roles.items()) if audience is None or r.audience == audience]

    def check(self) -> None:
        """Every audience an operation or role names must be declared by an installed package."""
        from .operations import operations

        for op in operations.all():
            for name in op.audiences:
                if name not in self._by_name:
                    raise ConfigurationError(f"{op.name} names the audience {name!r}, which nobody declares")
        for (aud, name), _role in self._roles.items():
            if aud not in self._by_name:
                raise ConfigurationError(f"the role {name!r} is for the audience {aud!r}, which nobody declares")


audiences = Audiences()


def offered(op, audience: str) -> bool:
    """Whether an operation is part of an audience's interface. Operations naming no audience are in every one."""
    return not op.audiences or audience in op.audiences
