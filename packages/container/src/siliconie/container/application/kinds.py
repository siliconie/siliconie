"""The kind taxonomy, which platform staff manage. Packages may ship kinds of their own, which staff cannot
archive."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import UUID

from siliconie.kernel import (ConfigurationError, Context, Contract, Mode, NotFound, contract, new_id, plugin, registry,
                              types)
from siliconie.kernel.settings import declared as declared_settings

from ..domain import rules
from ..domain.entities import ACTIVE, ARCHIVED, Container, Kind
from ..domain.errors import Blocked, Rejected
from .ports import now, refusals, store


def clean_settings(values: Any, field: str) -> dict[str, Any]:
    """Settings a kind or template gives to new containers: declared keys, valid values."""
    if not isinstance(values, dict):
        raise Rejected(field, "object_expected")
    out = {}
    for key, value in values.items():
        setting = declared_settings.get(key)
        if setting is None or setting.scope != "container":
            raise Rejected(field, "unknown_setting")
        try:
            out[key] = setting.clean(value)
        except ValueError:
            raise Rejected(field, "invalid_value") from None
    return out


def _check(kind: Kind, kinds: dict[str, Kind]) -> None:
    rules.check_code(kind.code)
    kind.name = rules.check_name(kind.name)
    rules.check_kind_parent(kind.code, kind.parent, kinds)
    unknown = [p for p in kind.parents if p not in kinds and p != kind.code]
    if unknown:
        raise Rejected("parents", "unknown_kind")
    kind.defaults = clean_settings(kind.defaults, "defaults")


def get(code: str) -> Kind:
    found = store().kinds.get(code)
    if found is None:
        raise NotFound(code="kind_not_found")
    return found


def define(ctx: Context | None, *, code: str, name: str, parent: str | None = None, abstract: bool = False,
           can_be_root: bool = False, parents: list[str] | None = None, isolates: bool = False,
           defaults: dict[str, Any] | None = None, package: str = "") -> Kind:
    s = store()
    kinds = s.kinds.all()
    with refusals():
        if code in kinds:
            raise Rejected("code", "taken")
        kind = Kind(id=new_id(), code=code, name=name, parent=parent, abstract=abstract, can_be_root=can_be_root,
                    parents=list(dict.fromkeys(parents or [])), isolates=isolates, defaults=defaults or {},
                    package=package, created_at=now())
        _check(kind, kinds)
    s.kinds.add(kind)
    if ctx is not None:
        ctx.changed("kind", resource=kind.id)
    return kind


def ensure(code: str, name: str, **options: Any) -> Kind:
    """The kind, defined the first time it is asked for. For packages and installs."""
    found = store().kinds.get(code)
    return found if found is not None else define(None, code=code, name=name, **options)


CHANGEABLE = ("name", "parent", "abstract", "can_be_root", "parents", "isolates", "defaults")


def update(ctx: Context, code: str, changes: dict[str, Any]) -> Kind:
    kind = get(code)
    changes = {k: v for k, v in changes.items() if k in CHANGEABLE and v is not None}
    for k, v in changes.items():
        setattr(kind, k, v)
    with refusals():
        _check(kind, store().kinds.all())
    store().kinds.save(kind)
    ctx.changed(*changes, resource=kind.id)
    return kind


def set_status(ctx: Context, code: str, archived: bool) -> Kind:
    kind = get(code)
    with refusals():
        if archived and kind.package:
            raise Blocked("kind_shipped", "This kind comes with a package and cannot be archived.")
        if not archived and kind.parent:
            above = store().kinds.get(kind.parent)
            if above is not None and not above.active:
                raise Blocked("parent_kind_archived", "Restore the broader kind first.")
    kind.status = ARCHIVED if archived else ACTIVE
    store().kinds.save(kind)
    ctx.changed("status", resource=kind.id)
    return kind


def tree() -> list[dict[str, Any]]:
    """The taxonomy as nested nodes, broadest kinds first."""
    kinds = store().kinds.all()
    below: dict[str | None, list[Kind]] = {}
    for k in kinds.values():
        below.setdefault(k.parent if k.parent in kinds else None, []).append(k)

    def node(k: Kind) -> dict[str, Any]:
        above = rules.defaults(k.parent, kinds) if k.parent in kinds else {}
        return {"code": k.code, "name": k.name, "abstract": k.abstract, "status": k.status,
                "inherited": {key: v for key, v in above.items() if key not in k.defaults},
                "children": [node(c) for c in sorted(below.get(k.code, []), key=lambda c: c.code)]}

    return [node(k) for k in sorted(below.get(None, []), key=lambda k: k.code)]


# Kinds as types ----------------------------------------------------------------------------------------------
#
# A package ships a kind by declaring a type below ``container`` and a plug-in of ``container.kind`` that serves
# it. The plug-in says how the kind is set up (its code, name, where it may sit, its defaults) and supplies its
# hooks. ``sync`` writes every declared kind into the kind table, so staff see and use it like any other.
#
#     # manifest.py
#     types=[TypeSpec("alpha.shop", extends="container", parent_version=1)],
#
#     @plugin("shop")
#     class ShopKind(ContainerKind):
#         type, code, label = "alpha.shop", "shop", "Shop"
#         can_be_root = isolates = True
#
# Staff may still add kinds of their own at runtime. A kind without a type takes its hooks from the nearest
# kind above it that has one, and in the end from the base's.

BASE = "container"
HOOKS = "container.kind"


@contract
class ContainerKind(Contract):
    """A kind of container: how it is set up, and the hooks the base calls in the same transaction as its own
    change. Every hook has a default, so a kind supplies only what it changes."""

    name = HOOKS
    mode = Mode.ALL
    type: ClassVar[str] = ""
    code: ClassVar[str] = ""  # the kind's code on containers; empty: the type's last part
    label: ClassVar[str] = ""  # its name, for people; empty: the code, capitalised
    can_be_root: ClassVar[bool] = False
    isolates: ClassVar[bool] = False
    parents: ClassVar[tuple[str, ...]] = ()  # kind codes it may sit under; empty: any
    defaults: ClassVar[dict[str, Any]] = {}  # settings each new container of this kind gets

    def on_create(self, ctx: Any, container: Container) -> None:
        """A container of this kind was made."""

    def on_status(self, ctx: Any, container: Container, before: str) -> None:
        """A container of this kind was suspended, archived or restored: ``container.status`` is the new one."""

    def describe(self, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
        """This kind's own part of how each container is shown, by id."""
        return {}


@plugin("container")
class AnyKind(ContainerKind):
    """The base's hooks, for every kind that has none nearer."""

    type = BASE


@plugin("platform")
class PlatformKind(ContainerKind):
    """The root of a platform. People who sign up there become members."""

    type, code, label = "container.platform", "platform", "Platform"
    can_be_root = isolates = True
    defaults = {"container.join_on_sign_up": True}


@plugin("organisation")
class OrganisationKind(ContainerKind):
    """A workspace people make of their own: a business, a school, a group."""

    type, code, label = "container.organisation", "organisation", "Organisation"
    can_be_root = isolates = True


PLUGINS = [AnyKind, PlatformKind, OrganisationKind]


@dataclass(frozen=True)
class Declared:
    """A kind that a package declares as a type."""

    type: str
    code: str
    package: str
    abstract: bool
    parent: str | None  # the parent type's kind code; None right under the base
    plugin: Any  # the plug-in class serving exactly this type, if any


def _own_plugins() -> dict[str, Any]:
    return {getattr(cls, "type", ""): cls for cls in registry.plugins(HOOKS).values()}


def declared() -> dict[str, Declared]:
    """Every kind declared as a type below ``container``, by code."""
    own = _own_plugins()
    codes: dict[str, str] = {}
    for name in types.descendants(BASE):
        cls = own.get(name)
        codes[name] = (getattr(cls, "code", "") if cls else "") or name.rsplit(".", 1)[-1]
    out: dict[str, Declared] = {}
    for name, code in codes.items():
        t = types.get(name)
        if code in out:
            raise ConfigurationError(f"the types {out[code].type} and {name} both declare the kind {code!r}")
        out[code] = Declared(type=name, code=code, package=t.package, abstract=t.spec.abstract,
                             parent=codes.get(t.parent), plugin=own.get(name))
    return out


def type_of(code: str) -> str | None:
    """The type a kind is declared as; None for a kind staff added."""
    found = declared().get(code)
    return found.type if found else None


def hook(code: str) -> ContainerKind:
    """The plug-in serving a kind: its type's (or the nearest type's above it), else the base's. A kind staff
    added takes the hooks of the nearest kind above it that is declared."""
    known, kinds, seen = declared(), store().kinds.all(), set()
    current: str | None = code
    while current and current not in seen:
        seen.add(current)
        if current in known:
            found = types.resolve(HOOKS, known[current].type)
            if found is not None:
                return found
        row = kinds.get(current)
        current = row.parent if row else None
    return types.resolve(HOOKS, BASE)


def describe(found: Container) -> dict[str, Any]:
    return hook(found.kind).describe([found.id]).get(found.id, {})


def sync() -> list[str]:
    """Write every declared kind into the kind table: added when missing; when there already, its place in the
    tree, whether it is abstract and which package ships it follow the declaration, and what staff may change
    (its name, defaults, where it may sit) is left as it is. Parents first. Answers the codes added."""
    known, added = declared(), []
    s = store()

    def depth(d: Declared) -> int:
        n, p = 0, d.parent
        while p:
            n, p = n + 1, known[p].parent
        return n

    for d in sorted(known.values(), key=lambda d: (depth(d), d.code)):
        cls = d.plugin
        row = s.kinds.get(d.code)
        if row is None:
            define(None, code=d.code, name=(getattr(cls, "label", "") if cls else "") or d.code.capitalize(),
                   parent=d.parent, abstract=d.abstract, can_be_root=bool(getattr(cls, "can_be_root", False)),
                   parents=list(getattr(cls, "parents", ()) or ()), isolates=bool(getattr(cls, "isolates", False)),
                   defaults=dict(getattr(cls, "defaults", {}) or {}), package=d.package)
            added.append(d.code)
        elif (row.parent, row.abstract, row.package) != (d.parent, d.abstract, d.package):
            row.parent, row.abstract, row.package = d.parent, d.abstract, d.package
            with refusals():
                _check(row, s.kinds.all())
            s.kinds.save(row)
    return added
