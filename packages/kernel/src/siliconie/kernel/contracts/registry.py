"""Contracts and plug-ins.

A contract is an interface plus its rules and conformance tests. A plug-in is a named implementation of one.
Decorators only mark classes; a package's manifest is what registers them ("declared, not discovered").
"""
from __future__ import annotations

from contextlib import contextmanager
from enum import StrEnum
from typing import Any, ClassVar, Iterator

from ..errors import ConfigurationError


class Mode(StrEnum):
    ONE = "one"      # a single implementation provides the service
    FIRST = "first"  # tried in order; the first answer wins
    ALL = "all"      # every implementation judges; any refusal wins
    EACH = "each"    # every implementation runs, independently


class Contract:
    """Base class of every contract. A contract class sets ``name``, ``version`` and ``mode``."""

    name: ClassVar[str] = ""
    version: ClassVar[int] = 1
    mode: ClassVar[Mode] = Mode.ONE

    # Set on plug-in classes by @plugin.
    plugin: ClassVar[str] = ""
    plugin_default: ClassVar[bool] = False
    plugin_opt_in: ClassVar[bool] = False  # active only when chosen in SILICONIE["plugins"]
    contract_version: ClassVar[int | None] = None  # the contract version a plug-in implements; None = current


def contract(cls: type[Contract]) -> type[Contract]:
    """Mark a class as a contract. Its package's manifest declares it."""
    if not cls.name:
        raise ConfigurationError(f"contract {cls.__qualname__} has no name")
    cls.__siliconie_contract__ = True  # type: ignore[attr-defined]
    return cls


def plugin(name: str, *, default: bool = False, opt_in: bool = False):
    """Mark a class as the plug-in ``name`` of the contract it subclasses. Its package's manifest registers it.
    ``default`` picks it when a single implementation is needed; ``opt_in`` keeps it inactive until chosen."""

    def mark(cls: type[Contract]) -> type[Contract]:
        cls.plugin = name
        cls.plugin_default = default
        cls.plugin_opt_in = opt_in
        return cls

    return mark


def contract_of(cls: type) -> type[Contract]:
    for base in cls.__mro__:
        if base.__dict__.get("__siliconie_contract__"):
            return base
    raise ConfigurationError(f"{cls.__qualname__} does not implement a contract")


class Registry:
    def __init__(self) -> None:
        self._contracts: dict[str, type[Contract]] = {}
        self._plugins: dict[str, dict[str, type[Contract]]] = {}
        self._instances: dict[tuple[str, str], Contract] = {}
        self._overrides: dict[str, tuple[Contract, ...]] = {}

    # Declaring -----------------------------------------------------------------------------------------------

    def declare(self, cls: type[Contract]) -> None:
        if not cls.__dict__.get("__siliconie_contract__"):
            raise ConfigurationError(f"{cls.__qualname__} is not marked with @contract")
        known = self._contracts.get(cls.name)
        if known is not None and known is not cls:
            raise ConfigurationError(f"two contracts are named {cls.name!r}")
        self._contracts[cls.name] = cls
        self._plugins.setdefault(cls.name, {})

    def register(self, cls: type[Contract]) -> None:
        if not cls.plugin:
            raise ConfigurationError(f"{cls.__qualname__} is not marked with @plugin")
        base = contract_of(cls)
        if self._contracts.get(base.name) is not base:
            raise ConfigurationError(f"{cls.__qualname__} implements {base.name!r}, "
                                     f"which no installed package declares")
        wanted = cls.contract_version if cls.contract_version is not None else base.version
        if wanted != base.version:
            raise ConfigurationError(
                f"plug-in {cls.plugin!r} implements {base.name} version {wanted}, "
                f"but version {base.version} is installed")
        known = self._plugins[base.name].get(cls.plugin)
        if known is not None and known is not cls:
            raise ConfigurationError(f"two plug-ins of {base.name} are named {cls.plugin!r}")
        self._plugins[base.name][cls.plugin] = cls

    # Looking up ----------------------------------------------------------------------------------------------

    def contract(self, name: str) -> type[Contract]:
        try:
            return self._contracts[name]
        except KeyError:
            raise ConfigurationError(f"no installed package declares the contract {name!r}") from None

    def plugins(self, name: str) -> dict[str, type[Contract]]:
        self.contract(name)
        return dict(self._plugins[name])

    def active(self, name: str) -> list[Any]:
        """The implementations of a contract in use, in order."""
        if name in self._overrides:
            return list(self._overrides[name])
        cls = self.contract(name)
        chosen = _configured(name)
        if chosen is None:
            available = [n for n, p in self._plugins[name].items() if not p.plugin_opt_in]
            if cls.mode == Mode.ONE:
                defaults = [n for n in available if self._plugins[name][n].plugin_default]
                chosen = defaults or available
            else:
                chosen = available
        if cls.mode == Mode.ONE and len(chosen) != 1:
            raise ConfigurationError(
                f"{name} needs exactly one implementation; found {len(chosen)}: {', '.join(chosen) or 'none'}. "
                f"Install one, or choose one in SILICONIE['plugins'][{name!r}].")
        return [self._instance(name, n) for n in chosen]

    def one(self, name: str) -> Any:
        return self.active(name)[0]

    def instance(self, name: str, plugin_name: str) -> Contract:
        """One plug-in of a contract by name, made once."""
        return self._instance(name, plugin_name)

    def _instance(self, name: str, plugin_name: str) -> Contract:
        key = (name, plugin_name)
        if key not in self._instances:
            try:
                cls = self._plugins[name][plugin_name]
            except KeyError:
                raise ConfigurationError(f"{name} has no plug-in named {plugin_name!r}") from None
            self._instances[key] = cls()
        return self._instances[key]

    # Testing -------------------------------------------------------------------------------------------------

    @contextmanager
    def use(self, name: str, *instances: Contract) -> Iterator[None]:
        """Use these instances for a contract inside the block. Meant for tests."""
        self.contract(name)
        before = self._overrides.get(name)
        self._overrides[name] = tuple(instances)
        try:
            yield
        finally:
            if before is None:
                self._overrides.pop(name, None)
            else:
                self._overrides[name] = before


def _configured(name: str) -> list[str] | None:
    from django.conf import settings

    value = getattr(settings, "SILICONIE", {}).get("plugins", {}).get(name)
    if value is None:
        return None
    return [value] if isinstance(value, str) else list(value)


registry = Registry()


def installed(contract_name: str):
    """The names of a contract's installed plug-ins, read when needed. Use it for a setting's choices."""
    return lambda: list(registry.plugins(contract_name))
