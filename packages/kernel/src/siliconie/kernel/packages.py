"""Packages and their manifests. A package declares everything the kernel needs to know in one manifest; the
kernel reads manifests and never inspects a package's code to find out what it offers.

    # notes/manifest.py
    manifest = Manifest(
        name="notes", version="1.0.0",
        requires={"kernel": ">=0.1"},
        commands=[create_note, list_notes],
        events=[NoteCreated],
        listeners=[index_note],
        permissions=["notes.note.create", "notes.note.read"],
        settings=settings,
    )

A Django app ``notes`` with a ``notes.manifest`` module is loaded when the kernel starts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any, Callable, Mapping, Sequence

from .contracts import registry
from .errors import ConfigurationError
from .events import events
from .operations import operation_of, operations
from .settings import Settings, declared

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class Integration:
    """Plugins and listeners a package adds only where another package is installed: ``module`` (a dotted path)
    is imported then, and its ``PLUGINS`` and ``LISTENERS`` are registered. So a package can work with another
    without needing it, such as thread carrying conversations about form answers."""

    package: str
    module: str
    version: str = ""  # the other package's versions it works with, such as ">=0.1.5,<0.2"
    # the other's type -> this one's traits, or this one's type -> the other's traits
    implements: Mapping[str, Sequence[str]] = field(default_factory=dict)


@dataclass
class Manifest:
    name: str
    version: str
    requires: Mapping[str, str] = field(default_factory=dict)
    commands: Sequence[Callable[..., Any]] = ()  # handlers marked with @command or @query
    events: Sequence[type] = ()
    listeners: Sequence[Callable[..., Any]] = ()
    permissions: Sequence[str] = ()
    settings: Settings | None = None
    contracts: Sequence[type] = ()  # extension points this package offers
    plugins: Sequence[type] = ()  # implementations this package provides
    templates: Sequence[Any] = ()  # delivery.Template objects
    personal_data: Sequence[Any] = ()  # personal.PersonalData: how to export and erase a person's data
    audiences: Sequence[Any] = ()  # audiences.Audience: interfaces this package adds
    roles: Sequence[Any] = ()  # audiences.Role: suggested bundles of this package's permissions
    relations: Sequence[Any] = ()  # relations.Relation: what a relationship to one of its records grants
    # What the package is for (siliconie.kernel.taxonomy): one line, a tier, categories (main first), tags, links.
    summary: str = ""
    tier: str = ""
    categories: Sequence[str] = ()
    tags: Sequence[str] = ()
    links: Mapping[str, str] = field(default_factory=dict)
    # What its codes mean, for people (gettext_lazy): error codes, and the codes it puts in ``fields``.
    messages: Mapping[str, Any] = field(default_factory=dict)
    field_messages: Mapping[str, Any] = field(default_factory=dict)
    # What each of its permissions lets people do, for people choosing what to give (gettext_lazy).
    permission_labels: Mapping[str, Any] = field(default_factory=dict)
    integrations: Sequence[Integration] = ()  # what it adds where other packages are installed
    # Types (siliconie.kernel.hierarchy): the types it owns, which may extend other packages' types; the traits
    # (contracts) its types implement; and which of its permissions fall under another's, so whoever holds the
    # other holds its too (a subtype's permission under its base's).
    types: Sequence[Any] = ()  # hierarchy.TypeSpec
    implements: Mapping[str, Sequence[str]] = field(default_factory=dict)  # type -> trait contract names
    permission_parents: Mapping[str, str] = field(default_factory=dict)  # own permission -> the one it falls under


installed: dict[str, Manifest] = {}


def _owned(manifest: Manifest, name: str, what: str) -> None:
    if not name.startswith(manifest.name + "."):
        raise ConfigurationError(f"{manifest.name}: the {what} {name!r} must start with '{manifest.name}.'")


def install(manifest: Manifest) -> None:
    """Check a manifest and register what it declares."""
    if not _NAME.match(manifest.name):
        raise ConfigurationError(f"{manifest.name!r} is not a valid package name")
    known = installed.get(manifest.name)
    if known is manifest:
        return
    if known is not None:
        raise ConfigurationError(f"two packages are named {manifest.name!r}")

    from .taxonomy import check as check_description

    manifest.tier, manifest.categories, manifest.tags = check_description(
        manifest.name, summary=manifest.summary, tier=manifest.tier, categories=manifest.categories,
        tags=manifest.tags, links=manifest.links)

    permissions = set(manifest.permissions)
    for p in permissions:
        _owned(manifest, p, "permission")
    ops = [operation_of(fn) for fn in manifest.commands]
    for op in ops:
        _owned(manifest, op.name, "operation")
        if op.permission not in permissions:
            raise ConfigurationError(f"{op.name} needs {op.permission!r}, which {manifest.name} does not declare")
    for cls in manifest.events:
        _owned(manifest, getattr(cls, "event_name", "?"), "event")
    if manifest.settings is not None and manifest.settings.package != manifest.name:
        raise ConfigurationError(f"{manifest.name}: its settings are declared for {manifest.settings.package!r}")
    for cls in manifest.contracts:
        _owned(manifest, cls.name, "contract")
    for t in manifest.templates:
        _owned(manifest, t.name, "template")
    for item in manifest.personal_data:
        _owned(manifest, item.name, "personal data")
    for p in manifest.permission_labels:
        if p not in permissions:
            raise ConfigurationError(f"{manifest.name}: it labels {p!r}, which it does not declare")
    for role in manifest.roles:
        for p in role.permissions:
            if p not in permissions:
                raise ConfigurationError(f"{manifest.name}: the role {role.name!r} names {p!r}, "
                                         f"which it does not declare")
    for p in manifest.permission_parents:
        if p not in permissions:
            raise ConfigurationError(f"{manifest.name}: it puts {p!r} under another permission, "
                                     f"but does not declare it")
    owned_types = {spec.name for spec in manifest.types}
    for type_name, traits in manifest.implements.items():
        for trait in traits:
            if type_name not in owned_types and not trait.startswith(f"{manifest.name}."):
                raise ConfigurationError(f"{manifest.name}: it says {type_name!r} implements {trait!r}, but neither "
                                         f"is its own")
    for link in manifest.integrations:
        for type_name, traits in link.implements.items():
            own = type_name in owned_types
            if not own and not type_name.startswith(f"{link.package}."):
                raise ConfigurationError(f"{manifest.name}: its integration with {link.package} says {type_name!r} "
                                         f"implements traits, but {type_name!r} is not {link.package}'s")
            for trait in traits:
                if not trait.startswith(f"{link.package if own else manifest.name}."):
                    whose = f"not {link.package}'s" if own else "not its own"
                    raise ConfigurationError(f"{manifest.name}: its integration with {link.package} says "
                                             f"{type_name!r} implements {trait!r}, which is {whose}")
    for rel in manifest.relations:
        _owned(manifest, rel.resource, "resource")
        for p in rel.permissions:
            if p not in permissions:
                raise ConfigurationError(
                    f"{manifest.name}: the relation {rel.name!r} on {rel.resource!r} names {p!r}, "
                    f"which it does not declare")

    from . import errors

    errors.explain(errors.messages, manifest.name, manifest.messages)
    errors.explain(errors.field_messages, manifest.name, manifest.field_messages)
    for cls in manifest.contracts:
        registry.declare(cls)
    for cls in manifest.plugins:
        registry.register(cls)
    for cls in manifest.events:
        events.declare(cls)
    for fn in manifest.listeners:
        events.listen(fn)
    for op in ops:
        operations.register(op)
    if manifest.settings is not None:
        declared.add(manifest.settings)
    if manifest.templates:
        from .delivery import templates

        for t in manifest.templates:
            templates.declare(t)
    if manifest.audiences or manifest.roles:
        from .audiences import audiences

        for a in manifest.audiences:
            audiences.declare(a)
        for role in manifest.roles:
            audiences.suggest(manifest.name, role)
    if manifest.relations:
        from .relations import relations

        for rel in manifest.relations:
            relations.declare(rel)
    if manifest.personal_data:
        from .personal import personal_data

        for item in manifest.personal_data:
            personal_data.declare(item)
    if manifest.types or manifest.implements or manifest.permission_parents:
        from .hierarchy import declare_all

        declare_all(manifest.name, manifest.types, manifest.implements, manifest.permission_parents)
    installed[manifest.name] = manifest


def check_requirements() -> None:
    from .audiences import audiences
    from .versions import satisfies

    audiences.check()

    for manifest in installed.values():
        for name, spec in manifest.requires.items():
            found = installed.get(name)
            if found is None:
                raise ConfigurationError(f"{manifest.name} needs the package {name!r}, which is not installed")
            if spec and not satisfies(found.version, spec):
                raise ConfigurationError(
                    f"{manifest.name} needs {name} {spec}, but {name} {found.version} is installed")


def enabled(package: str, container: Any) -> bool:
    """Whether a package's operations are offered in a container. The kernel is always on; others can be turned
    off per container with the setting ``kernel.packages.disabled``, which containers below inherit."""
    if package == "kernel":
        return True
    from .settings import resolve

    return package not in (resolve("kernel.packages.disabled", container) or [])


def load_installed() -> None:
    """Install the manifest of every Django app that has one, the kernel first."""
    from django.apps import apps

    for app in apps.get_app_configs():
        try:
            module = import_module(f"{app.name}.manifest")
        except ModuleNotFoundError as exc:
            if exc.name == f"{app.name}.manifest":
                continue
            raise
        manifest = getattr(module, "manifest", None)
        if isinstance(manifest, Manifest):
            install(manifest)
    check_requirements()
    integrate()
    check_types()


def check_types() -> None:
    """Check the type tree and inherited events once every package and integration is in."""
    from .hierarchy import types

    types.check({m.name: m.requires for m in installed.values()})
    events.check()


def integrate() -> None:
    """Register each installed package's integrations with the other packages that are installed too."""
    from .hierarchy import types
    from .versions import satisfies

    for manifest in list(installed.values()):
        for link in manifest.integrations:
            if not link.module.startswith(f"siliconie.{manifest.name}."):
                raise ConfigurationError(f"{manifest.name}: the integration {link.module!r} is not its own")
            other = installed.get(link.package)
            if other is None or (link.version and not satisfies(other.version, link.version)):
                continue
            module = import_module(link.module)
            for cls in getattr(module, "PLUGINS", ()):
                registry.register(cls)
            for type_name, traits in link.implements.items():
                types.implement(manifest.name, type_name, traits)
            for fn in getattr(module, "LISTENERS", ()):
                events.listen(fn)


def about(manifest: Manifest, *, version: bool = False) -> dict[str, Any]:
    """What a package says about itself, for clients and catalogues. The version only when asked: it tells an
    attacker what to try, so open answers leave it out."""
    from .taxonomy import label

    out: dict[str, Any] = {"name": manifest.name, "summary": manifest.summary, "tier": manifest.tier,
                           "categories": [{"code": c, "label": label(c)} for c in manifest.categories],
                           "tags": list(manifest.tags), "links": dict(manifest.links),
                           # a container can be licensed for it: it has operations, and is not always on
                           "licensable": manifest.tier not in ("kernel", "core") and bool(manifest.commands)}
    if manifest.types:
        out["types"] = [{"name": s.name, "extends": s.extends or None, "abstract": s.abstract,
                         "implements": sorted(manifest.implements.get(s.name, ())), "summary": s.summary}
                        for s in manifest.types]
    if version:
        out["version"] = manifest.version
    return out
