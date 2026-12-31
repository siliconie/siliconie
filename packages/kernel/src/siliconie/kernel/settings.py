"""Settings: declared by each package, stored and resolved by the kernel.

    settings = Settings("identity", [
        Choice("authenticators.default", default="password", choices=installed("identity.authenticator")),
        Duration("session.lifetime", default="30d", maximum="90d"),
        Bool("signup.open", default=True),
    ])

A value is looked up from the nearest container up to the root, then the package default; the nearest value wins,
unless a container above it has locked the setting.

A ``personal`` setting may also be set by an actor for themselves: for one container (and those below it) or for
the whole platform. Their nearest own value wins over the containers' values, unless a container has locked the
setting, which then holds for everyone.
"""
from __future__ import annotations

import re
from dataclasses import KW_ONLY, dataclass, field, replace
from typing import Any, Callable, Iterable, Sequence
from uuid import UUID

from .errors import ConfigurationError

PLATFORM = "platform"    # set only at the root container
CONTAINER = "container"  # set at any container

Choices = Sequence[str] | Callable[[], Iterable[str]]


@dataclass(frozen=True)
class Setting:
    key: str
    _: KW_ONLY
    default: Any = None
    scope: str = CONTAINER
    permission: str = ""  # an extra permission needed to change it, beyond kernel.settings.set
    label: str = ""
    personal: bool = False  # an actor may set their own value (kernel.settings.set_mine)
    # Called as check(ctx, value) before an actor's own value is kept; raises the kernel's errors to refuse it.
    check: Callable[[Any, Any], None] | None = field(default=None, compare=False)

    def clean(self, value: Any) -> Any:
        """Check and normalise a value. Raise ``ValueError`` with a short code when it is not valid."""
        return value


@dataclass(frozen=True, kw_only=True)
class Text(Setting):
    max_length: int = 1000

    def clean(self, value: Any) -> Any:
        if not isinstance(value, str):
            raise ValueError("text_expected")
        if len(value) > self.max_length:
            raise ValueError("too_long")
        return value


@dataclass(frozen=True, kw_only=True)
class Number(Setting):
    minimum: float | None = None
    maximum: float | None = None
    integer: bool = True

    def clean(self, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("number_expected")
        if self.integer and not float(value).is_integer():
            raise ValueError("integer_expected")
        if self.minimum is not None and value < self.minimum:
            raise ValueError("too_small")
        if self.maximum is not None and value > self.maximum:
            raise ValueError("too_large")
        return int(value) if self.integer else float(value)


@dataclass(frozen=True, kw_only=True)
class Bool(Setting):
    def clean(self, value: Any) -> Any:
        if not isinstance(value, bool):
            raise ValueError("boolean_expected")
        return value


_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def seconds(value: Any) -> int:
    """Read a duration: a number of seconds, or text such as ``"30d"``, ``"12h"``, ``"15m"`` or ``"45s"``."""
    if isinstance(value, bool):
        raise ValueError("duration_expected")
    if isinstance(value, int):
        if value < 0:
            raise ValueError("duration_expected")
        return value
    if isinstance(value, str):
        m = re.fullmatch(r"(\d+)([smhd])", value.strip())
        if m:
            return int(m.group(1)) * _UNITS[m.group(2)]
    raise ValueError("duration_expected")


@dataclass(frozen=True, kw_only=True)
class Duration(Setting):
    """Stored as a number of seconds."""

    minimum: Any = None
    maximum: Any = None

    def clean(self, value: Any) -> Any:
        n = seconds(value)
        if self.minimum is not None and n < seconds(self.minimum):
            raise ValueError("too_short")
        if self.maximum is not None and n > seconds(self.maximum):
            raise ValueError("too_long")
        return n


def _options(choices: Choices) -> list[str]:
    return list(choices() if callable(choices) else choices)


@dataclass(frozen=True, kw_only=True)
class Choice(Setting):
    choices: Choices = ()

    def clean(self, value: Any) -> Any:
        if not isinstance(value, str) or value not in _options(self.choices):
            raise ValueError("not_allowed")
        return value


@dataclass(frozen=True, kw_only=True)
class Many(Setting):
    choices: Choices = ()

    def clean(self, value: Any) -> Any:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError("list_expected")
        allowed = _options(self.choices)
        if any(v not in allowed for v in value):
            raise ValueError("not_allowed")
        return list(dict.fromkeys(value))


@dataclass(frozen=True, kw_only=True)
class Json(Setting):
    def clean(self, value: Any) -> Any:
        if not isinstance(value, (dict, list, str, int, float, bool)) and value is not None:
            raise ValueError("json_expected")
        return value


@dataclass(frozen=True, kw_only=True)
class SecretRef(Setting):
    """A reference to a secret in the secret store, such as ``secret://identity/google``. Never the secret."""

    def clean(self, value: Any) -> Any:
        if not isinstance(value, str) or not re.fullmatch(r"secret://[a-z0-9_.\-/]+", value):
            raise ValueError("secret_reference_expected")
        return value


class Settings:
    """A package's settings. Keys are written without the package name; the kernel adds it."""

    def __init__(self, package: str, items: Sequence[Setting]) -> None:
        self.package = package
        self.items: list[Setting] = []
        for item in items:
            if item.scope not in (PLATFORM, CONTAINER):
                raise ConfigurationError(f"{package}.{item.key}: unknown scope {item.scope!r}")
            default = item.default
            if isinstance(item, Duration) and default is not None:
                default = item.clean(default)  # stored as seconds, like the values
            self.items.append(replace(item, key=f"{package}.{item.key}", default=default))


class Declared:
    def __init__(self) -> None:
        self._by_key: dict[str, Setting] = {}

    def add(self, settings: Settings) -> None:
        for item in settings.items:
            if item.key in self._by_key and self._by_key[item.key] != item:
                raise ConfigurationError(f"two settings are named {item.key!r}")
            self._by_key[item.key] = item

    def get(self, key: str) -> Setting | None:
        return self._by_key.get(key)

    def keys(self, prefix: str = "") -> list[str]:
        return sorted(k for k in self._by_key if not prefix or k == prefix or k.startswith(prefix + "."))


declared = Declared()


@dataclass(frozen=True)
class Resolved:
    key: str
    value: Any
    source: UUID | None  # the container whose value is used; None means the package default
    locked_by: UUID | None  # the container that locked it, if any
    mine: bool = False  # the value is the actor's own, set where ``source`` says


CACHE_SECONDS = 300


def _cache():
    from .contracts import registry

    return registry.one("kernel.cache")


def _version(key: str) -> int:
    return _cache().get(f"setting-version:{key}") or 0


def changed(key: str) -> None:
    """Make cached values of ``key`` stale: now, and again when the transaction commits, so a value read by
    another request before the commit is not kept."""
    from django.db import transaction

    _cache().incr(f"setting-version:{key}")
    transaction.on_commit(lambda: _cache().incr(f"setting-version:{key}"))


def explain(key: str, container: Any) -> Resolved:
    from .builtins import cache_key

    if declared.get(key) is None:
        raise LookupError(f"no installed package declares the setting {key!r}")
    ck = cache_key(container, "setting", key, _version(key))
    found = _cache().get(ck)
    if found is None:
        found = _explain(key, container)
        _cache().set(ck, found, CACHE_SECONDS)
    return found


def _explain(key: str, container: Any) -> Resolved:
    from .models import SettingValue

    setting = declared.get(key)
    assert setting is not None
    path = _platform_path(setting, container)
    rows = {r.container_id: r for r in SettingValue.objects.filter(key=key, container_id__in=path)}
    value, source, locked_by = setting.default, None, None
    for cid in path:  # root first
        row = rows.get(cid)
        if row is None:
            continue
        value, source = row.value, cid
        if row.locked:
            locked_by = cid
            break
    return Resolved(key, value, source, locked_by)


def _platform_path(setting: Setting, container: Any) -> list[Any]:
    """Where a setting is looked up, root first. A platform setting is set once, for the whole platform: a place
    standing on its own (its own root, not under the platform) reads it from the platform too."""
    path = list(container.path)
    if setting.scope != PLATFORM:
        return path
    try:
        from .contracts import registry

        platform = registry.one("kernel.container_directory").platform()
    except Exception:  # no directory here (some tests)
        return path
    if platform is not None and platform.id not in path:
        return [platform.id, *path]
    return path


def explain_for(key: str, container: Any, actor: Any) -> Resolved:
    """As ``explain``, and for a personal setting, the actor's own nearest value when they set one and no
    container locked the setting."""
    base = explain(key, container)
    setting = declared.get(key)
    actor_id = getattr(actor, "id", actor)
    if actor_id is None or setting is None or not setting.personal or base.locked_by is not None:
        return base
    from .builtins import cache_key
    from .models import ActorSettingValue

    ck = cache_key(container, "my-setting", actor_id, key, _version(key))
    found = _cache().get(ck)
    if found is None:
        rows = {r.container_id: r.value for r in ActorSettingValue.objects.filter(
            actor_id=actor_id, key=key, container_id__in=container.path)}
        found = ("", None)
        for cid in reversed(container.path):  # nearest first
            if cid in rows:
                found = ("mine", (cid, rows[cid]))
                break
        _cache().set(ck, found, CACHE_SECONDS)
    if found[0] != "mine":
        return base
    cid, value = found[1]
    return Resolved(key, value, cid, None, mine=True)


def resolve(key: str, container: Any, actor: Any = None) -> Any:
    if actor is not None:
        return explain_for(key, container, actor).value
    return explain(key, container).value


def describe(setting: Setting) -> dict[str, Any]:
    """What a client needs to show and edit a setting: its type, words, scope, default and choices."""
    out: dict[str, Any] = {"type": type(setting).__name__.lower(), "label": str(setting.label or setting.key),
                           "scope": setting.scope, "default": setting.default, "personal": setting.personal}
    if isinstance(setting, (Choice, Many)):
        out["choices"] = _options(setting.choices)
    return out
