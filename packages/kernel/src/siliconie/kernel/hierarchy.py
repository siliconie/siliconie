"""Types: packages as classes. A package declares the types it owns in its manifest; a type may extend another
type, which may be another package's, to any depth. A base type names the contract its subtypes supply (its
hooks), and a type may say which traits it implements. The kernel checks all of it once every package is
installed, and resolves a type's plug-in for a contract the way a method is resolved: the type's own, else its
parent's, and so on up.

    # actor/manifest.py
    types=[TypeSpec("actor", abstract=True, hooks="actor.kind", summary="Anyone or anything that acts"),
           TypeSpec("person", extends="actor", summary="A human who signs in")],

    # device/manifest.py
    types=[TypeSpec("device", extends="actor", parent_version=1)],
    implements={"device": ["tracking.trackable"]},

A plug-in serves a type by setting ``type`` on its class, as engagement targets and thread subjects already do:

    @plugin("person")
    class PersonKind(ActorKind):
        type = "person"

Records follow the same tree: a base package keeps the fields every subtype shares, and each subtype keeps its own
table whose primary key is the base row's id. Other packages point only at the base.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterable, Iterator, Mapping, Sequence

from .errors import ConfigurationError

_NAME = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")

# Actor kinds the kernel knows without any package: nobody, and the kernel itself.
BUILT_IN_ACTORS = frozenset({"anonymous", "system"})
ACTOR = "actor"


@dataclass(frozen=True)
class TypeSpec:
    """A type a package owns. ``extends`` names its parent; ``abstract`` types are never made on their own;
    ``hooks`` is the contract every concrete type below it must supply a plug-in for; ``parent_version`` is the
    version of the parent it was written against (empty: any)."""

    name: str
    extends: str = ""
    abstract: bool = False
    hooks: str = ""
    version: int = 1
    parent_version: int | None = None
    summary: str = ""


@dataclass(frozen=True)
class Type:
    spec: TypeSpec
    package: str

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def parent(self) -> str:
        return self.spec.extends


class Types:
    def __init__(self, registry: Any = None) -> None:
        self._registry = registry  # the contract registry to resolve plug-ins in; the kernel's when None
        self._types: dict[str, Type] = {}
        self._implements: dict[str, set[str]] = {}
        self._implementer: dict[tuple[str, str], str] = {}  # (type, trait) -> the package that said so
        self._permission_parents: dict[str, str] = {}

    # Declaring ---------------------------------------------------------------------------------------------

    def declare(self, package: str, spec: TypeSpec) -> None:
        if not _NAME.match(spec.name):
            raise ConfigurationError(f"{package}: {spec.name!r} is not a valid type name")
        if "." in spec.name and not spec.name.startswith(package + "."):
            raise ConfigurationError(f"{package}: the type {spec.name!r} must start with '{package}.' or have no dot")
        if spec.name in BUILT_IN_ACTORS:
            raise ConfigurationError(f"{package}: the type {spec.name!r} is the kernel's own")
        if spec.extends == spec.name:
            raise ConfigurationError(f"{package}: the type {spec.name!r} extends itself")
        known = self._types.get(spec.name)
        if known is not None and (known.package != package or known.spec != spec):
            raise ConfigurationError(f"two types are named {spec.name!r} ({known.package} and {package})")
        self._types[spec.name] = Type(spec, package)

    def implement(self, package: str, type_name: str, traits: Iterable[str]) -> None:
        traits = list(traits)
        self._implements.setdefault(type_name, set()).update(traits)
        for trait in traits:
            self._implementer[(type_name, trait)] = package

    def cover(self, package: str, permission: str, parent: str) -> None:
        """``permission`` falls under ``parent``: whoever holds ``parent`` holds ``permission`` too."""
        if not permission.startswith(package + "."):
            raise ConfigurationError(f"{package}: the permission {permission!r} must start with '{package}.'")
        if permission == parent:
            raise ConfigurationError(f"{package}: the permission {permission!r} falls under itself")
        known = self._permission_parents.get(permission)
        if known is not None and known != parent:
            raise ConfigurationError(f"{permission!r} falls under both {known!r} and {parent!r}")
        self._permission_parents[permission] = parent

    # Looking up --------------------------------------------------------------------------------------------

    def get(self, name: str) -> Type | None:
        return self._types.get(name)

    def known(self, name: str) -> bool:
        return name in self._types

    def names(self) -> list[str]:
        return sorted(self._types)

    def lineage(self, name: str) -> list[str]:
        """The type and its ancestors, nearest first: ``["person", "actor"]``. Empty for an unknown type."""
        out: list[str] = []
        current = self._types.get(name)
        while current is not None and current.name not in out:
            out.append(current.name)
            current = self._types.get(current.parent) if current.parent else None
        return out

    def is_a(self, name: str, base: str) -> bool:
        return base in self.lineage(name)

    def children(self, name: str) -> list[str]:
        return sorted(t.name for t in self._types.values() if t.parent == name)

    def descendants(self, name: str, *, concrete: bool = False) -> list[str]:
        """Every type below ``name`` at any depth, not ``name`` itself."""
        out = [t.name for t in self._types.values() if t.name != name and self.is_a(t.name, name)]
        if concrete:
            out = [n for n in out if not self._types[n].spec.abstract]
        return sorted(out)

    def kinds(self, base: str) -> list[str]:
        """The types that can be made under ``base``: itself when concrete, and every concrete type below it."""
        found = self._types.get(base)
        own = [base] if found is not None and not found.spec.abstract else []
        return own + self.descendants(base, concrete=True)

    def traits(self, name: str) -> set[str]:
        """The traits a type implements, its own and every ancestor's: an interface is inherited."""
        out: set[str] = set()
        for t in self.lineage(name):
            out |= self._implements.get(t, set())
        return out

    def implements(self, name: str, trait: str) -> bool:
        return trait in self.traits(name)

    def implementers(self, trait: str, *, concrete: bool = True) -> list[str]:
        """Every type that implements ``trait``, including through an ancestor."""
        out = [n for n in self._types if self.implements(n, trait)]
        if concrete:
            out = [n for n in out if not self._types[n].spec.abstract]
        return sorted(out)

    def hooks(self, name: str) -> list[str]:
        """The hook contracts a type must supply: those named by itself and its ancestors, nearest first."""
        out: list[str] = []
        for t in self.lineage(name):
            hook = self._types[t].spec.hooks
            if hook and hook not in out:
                out.append(hook)
        return out

    def resolve(self, contract: str, name: str) -> Any | None:
        """The plug-in of ``contract`` that serves type ``name``: the one for the type itself, else for its
        parent, and so on up, like a method. ``None`` when nothing on the way serves it."""
        by_type = _plugins_by_type(self.contracts, contract)
        for t in self.lineage(name) or [name]:
            if t in by_type:
                return self.contracts.instance(contract, by_type[t])
        return None

    def serving(self, trait: str, name: str) -> Any | None:
        """The plug-in in use (test overrides included) that serves ``name`` for ``trait``: the one for the type
        itself, else for its nearest ancestor. ``None`` unless ``name`` is declared to implement ``trait``, so a
        package serves only the types it, or the type's owner, says implement it."""
        if not self.implements(name, trait):
            return None
        active = {getattr(impl, "type", ""): impl for impl in self.contracts.active(trait)}
        for t in self.lineage(name):
            if t in active:
                return active[t]
        return None

    def served(self, trait: str) -> list[str]:
        """The concrete types declared to implement ``trait`` that a plug-in in use serves."""
        return [n for n in self.implementers(trait) if self.serving(trait, n) is not None]

    @contextmanager
    def use(self, package: str, *specs: TypeSpec, implements: Mapping[str, Sequence[str]] | None = None
            ) -> Iterator[None]:
        """Declare these types, and the traits they implement, inside the block. Meant for tests."""
        saved = (dict(self._types), {k: set(v) for k, v in self._implements.items()}, dict(self._implementer))
        try:
            for spec in specs:
                self.declare(package, spec)
            for name, traits in (implements or {}).items():
                self.implement(package, name, traits)
            yield
        finally:
            self._types, self._implements, self._implementer = saved

    @property
    def contracts(self) -> Any:
        if self._registry is not None:
            return self._registry
        from .contracts import registry

        return registry

    def covering(self, permission: str) -> list[str]:
        """The permission and every permission it falls under, nearest first."""
        out = [permission]
        while out[-1] in self._permission_parents and self._permission_parents[out[-1]] not in out:
            out.append(self._permission_parents[out[-1]])
        return out

    # Actors ------------------------------------------------------------------------------------------------

    def actor_kinds(self) -> frozenset[str]:
        """The actor kinds this platform accepts: the kernel's own, and the concrete types below ``actor`` that
        installed packages declare (the actor package declares the base, person and organisation)."""
        return BUILT_IN_ACTORS | frozenset(self.kinds(ACTOR))

    def is_actor_kind(self, kind: str) -> bool:
        if kind in BUILT_IN_ACTORS:
            return True
        found = self._types.get(kind)
        return found is not None and not found.spec.abstract and self.is_a(kind, ACTOR)

    # Checking ----------------------------------------------------------------------------------------------

    def check(self, requires: Mapping[str, Mapping[str, str]] | None = None) -> None:
        """Check the whole tree once every package is installed: parents exist and are a package's own or one it
        requires, no type is its own ancestor, versions match, every concrete type supplies its hooks, and every
        declared trait is a contract with a plug-in serving the type."""
        registry = self.contracts
        requires = requires or {}
        for t in self._types.values():
            if not t.parent:
                continue
            parent = self._types.get(t.parent)
            if parent is None:
                raise ConfigurationError(f"{t.package}: the type {t.name!r} extends {t.parent!r}, which no "
                                         f"installed package declares")
            if parent.package != t.package and parent.package not in requires.get(t.package, {}):
                raise ConfigurationError(f"{t.package}: the type {t.name!r} extends {t.parent!r} of "
                                         f"{parent.package}, so it must require {parent.package}")
            if t.spec.parent_version is not None and t.spec.parent_version != parent.spec.version:
                raise ConfigurationError(
                    f"{t.package}: the type {t.name!r} was written for {t.parent} version {t.spec.parent_version}, "
                    f"but version {parent.spec.version} is installed")
        for name in self._types:
            seen: list[str] = []
            current: str = name
            while current:
                if current in seen:
                    raise ConfigurationError(f"the types {' > '.join(seen + [current])} extend one another in a circle")
                seen.append(current)
                found = self._types.get(current)
                current = found.parent if found else ""
        for t in self._types.values():
            for hook in self.hooks(t.name):
                registry.contract(hook)
                if not t.spec.abstract and self.resolve(hook, t.name) is None:
                    raise ConfigurationError(
                        f"{t.package}: the type {t.name!r} needs a plug-in of {hook!r} (set type = {t.name!r}), "
                        f"or one for a type it extends")
        for (name, trait), package in self._implementer.items():
            if name not in self._types:
                raise ConfigurationError(f"{package}: it says {name!r} implements {trait!r}, but no installed "
                                         f"package declares the type {name!r}")
            registry.contract(trait)
            if self.resolve(trait, name) is None:
                raise ConfigurationError(
                    f"{package}: it says {name!r} implements {trait!r}, but no plug-in of {trait!r} serves "
                    f"{name!r} or a type it extends")
        declared = _declared_permissions()
        for permission, parent in self._permission_parents.items():
            if parent not in declared:
                raise ConfigurationError(f"{permission!r} falls under {parent!r}, which no installed package declares")


def _plugins_by_type(registry: Any, contract: str) -> dict[str, str]:
    """For one contract, which plug-in serves which type (``type`` set on the plug-in class)."""
    out: dict[str, str] = {}
    for plugin_name, cls in registry.plugins(contract).items():
        served = getattr(cls, "type", "")
        if served:
            if served in out and out[served] != plugin_name:
                raise ConfigurationError(f"two plug-ins of {contract} serve the type {served!r}: "
                                         f"{out[served]} and {plugin_name}")
            out[served] = plugin_name
    return out


def _declared_permissions() -> set[str]:
    from .packages import installed

    return {p for m in installed.values() for p in m.permissions}


types = Types()


def declare_all(package: str, specs: Sequence[TypeSpec], implements: Mapping[str, Sequence[str]],
                permission_parents: Mapping[str, str]) -> None:
    for spec in specs:
        types.declare(package, spec)
    for name, traits in implements.items():
        types.implement(package, name, traits)
    for permission, parent in permission_parents.items():
        types.cover(package, permission, parent)
