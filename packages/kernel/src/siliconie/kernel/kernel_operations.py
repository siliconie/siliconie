"""The kernel's own operations: changing and showing settings."""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.utils import timezone

from .context import Context
from .errors import Forbidden, Invalid
from .events import event
from .operations import command, query
from .pipeline import authorize
from .settings import PLATFORM, changed, declared, explain

ADMIN = ("platform", "manage")  # the kernel's administration operations


@event("kernel.change.told")
class ChangeTold:
    """A change someone made inside a place by a decision that says the place should hear of it, such as platform
    staff acting there. Listeners tell the place's owners, and others."""

    operation: str
    actor: UUID
    container: UUID
    resource_type: str
    resource_id: str
    decided_by: str


@event("kernel.setting.changed")
class SettingChanged:
    key: str
    container: UUID
    locked: bool


@dataclass
class SetSetting:
    key: str
    value: Any
    locked: bool = False


@dataclass
class UnsetSetting:
    key: str


@dataclass
class ShowSettings:
    prefix: str = ""


def _setting(key: str):
    setting = declared.get(key)
    if setting is None:
        raise Invalid(fields={"key": "unknown_setting"})
    return setting


def _view(key: str, ctx: Context) -> dict[str, Any]:
    from .settings import describe

    r = explain(key, ctx.container)
    return {"key": r.key, "value": r.value, "source": r.source, "locked_by": r.locked_by,
            "locked_here": r.locked_by == ctx.container.id, **describe(_setting(key))}


def _check_change(ctx: Context, key: str):
    from .models import SettingValue

    setting = _setting(key)
    if setting.permission:
        authorize(ctx, setting.permission)
    if setting.scope == PLATFORM and not ctx.container.is_root:
        raise Invalid(_("This setting can only be set for the whole platform."), fields={"key": "platform_only"})
    if SettingValue.objects.filter(key=key, container_id__in=ctx.container.path[:-1], locked=True).exists():
        raise Forbidden(_("A container above this one has locked this setting."), code="setting_locked")
    return setting


@command("kernel.settings.set", permission="kernel.settings.change", audiences=ADMIN)
def set_setting(ctx: Context, data: SetSetting) -> dict[str, Any]:
    from .models import SettingValue

    setting = _check_change(ctx, data.key)
    try:
        value = setting.clean(data.value)
    except ValueError as exc:
        raise Invalid(fields={"value": str(exc)}) from None
    SettingValue.objects.update_or_create(
        container_id=ctx.container.id, key=data.key,
        defaults={"value": value, "locked": data.locked, "updated_by": ctx.actor.id, "updated_at": timezone.now()})
    changed(data.key)
    ctx.emit(SettingChanged(key=data.key, container=ctx.container.id, locked=data.locked))
    return _view(data.key, ctx)


@command("kernel.settings.unset", permission="kernel.settings.change", audiences=ADMIN)
def unset_setting(ctx: Context, data: UnsetSetting) -> dict[str, Any]:
    from .models import SettingValue

    _check_change(ctx, data.key)
    deleted, _by_model = SettingValue.objects.filter(container_id=ctx.container.id, key=data.key).delete()
    if deleted:
        changed(data.key)
        ctx.emit(SettingChanged(key=data.key, container=ctx.container.id, locked=False))
    return _view(data.key, ctx)


@query("kernel.settings.show", permission="kernel.settings.read", audiences=ADMIN)
def show_settings(ctx: Context, data: ShowSettings) -> list[dict[str, Any]]:
    return [_view(key, ctx) for key in declared.keys(data.prefix)]


# Personal settings ---------------------------------------------------------------------------------------------

MINE = ("member", "manage")  # a person's own settings, from the account pages or a business's


@dataclass
class MySettings:
    prefix: str = ""


@dataclass
class SetMine:
    key: str
    value: Any
    everywhere: bool = True  # for the whole platform; False: for this container and those below it


@dataclass
class UnsetMine:
    key: str
    everywhere: bool = True


@dataclass
class TheirSettings:
    actor: UUID
    prefix: str = ""


def _personal(key: str):
    setting = _setting(key)
    if not setting.personal:
        raise Invalid(_("People cannot set this setting for themselves."), fields={"key": "not_personal"})
    return setting


def _my_view(key: str, ctx: Context, actor: Any) -> dict[str, Any]:
    from .models import ActorSettingValue
    from .settings import describe, explain_for

    r = explain_for(key, ctx.container, actor)
    base = explain(key, ctx.container)
    own = {row.container_id: row.value for row in ActorSettingValue.objects.filter(
        actor_id=getattr(actor, "id", actor), key=key, container_id__in=ctx.container.path)}
    root = ctx.container.path[0]
    return {"key": key, "value": r.value, "mine": r.mine, "everywhere": r.mine and r.source == root,
            "set_here": ctx.container.id in own, "set_everywhere": root in own,
            "default": base.value, "locked": base.locked_by is not None, **describe(_setting(key)),
            "default_of_package": _setting(key).default}


def _my_keys(prefix: str) -> list[str]:
    return [k for k in declared.keys(prefix) if declared.get(k).personal]


@query("kernel.settings.mine", permission="kernel.settings.mine", audiences=MINE)
def my_settings(ctx: Context, data: MySettings) -> list[dict[str, Any]]:
    """The settings a person may set for themselves, with their own value where they set one."""
    return [_my_view(key, ctx, ctx.actor) for key in _my_keys(data.prefix)]


@command("kernel.settings.set_mine", permission="kernel.settings.mine", audiences=MINE)
def set_mine(ctx: Context, data: SetMine) -> dict[str, Any]:
    """Set one of my own settings, for the whole platform or for this container."""
    from .models import ActorSettingValue, SettingValue

    setting = _personal(data.key)
    if ctx.actor.id is None or ctx.actor.system:
        raise Forbidden(code="person_required")
    if SettingValue.objects.filter(key=data.key, container_id__in=ctx.container.path, locked=True).exists():
        raise Forbidden(_("This setting is fixed here and cannot be changed."), code="setting_locked")
    try:
        value = setting.clean(data.value)
    except ValueError as exc:
        raise Invalid(fields={"value": str(exc)}) from None
    if setting.check is not None:
        setting.check(ctx, value)
    where = ctx.container.path[0] if data.everywhere else ctx.container.id
    ActorSettingValue.objects.update_or_create(actor_id=ctx.actor.id, container_id=where, key=data.key,
                                               defaults={"value": value, "updated_at": timezone.now()})
    changed(data.key)
    ctx.changed(data.key, resource=ctx.actor.id)
    return _my_view(data.key, ctx, ctx.actor)


@command("kernel.settings.unset_mine", permission="kernel.settings.mine", audiences=MINE)
def unset_mine(ctx: Context, data: UnsetMine) -> dict[str, Any]:
    """Go back to the default for one of my own settings."""
    from .models import ActorSettingValue

    setting = _personal(data.key)
    if setting.check is not None:
        setting.check(ctx, explain(data.key, ctx.container).value)
    where = ctx.container.path[0] if data.everywhere else ctx.container.id
    if ActorSettingValue.objects.filter(actor_id=ctx.actor.id, container_id=where, key=data.key).delete()[0]:
        changed(data.key)
        ctx.changed(data.key, resource=ctx.actor.id)
    return _my_view(data.key, ctx, ctx.actor)


@query("kernel.settings.of_actor", permission="kernel.settings.read", audiences=ADMIN)
def their_settings(ctx: Context, data: TheirSettings) -> list[dict[str, Any]]:
    """Someone's own settings as they apply here, for staff helping them."""
    return [_my_view(key, ctx, data.actor) for key in _my_keys(data.prefix)]


# Secrets ------------------------------------------------------------------------------------------------------

@event("kernel.secret.changed")
class SecretChanged:
    """A secret was set or removed. Never carries the value."""

    name: str
    container: UUID
    removed: bool


@dataclass
class SetSecret:
    name: str
    value: str


@dataclass
class SecretName:
    name: str


def _secret_name(raw: str) -> str:
    from .vault import secret_name

    try:
        return secret_name(raw)
    except ValueError as exc:
        raise Invalid(fields={"name": str(exc)}) from None


@command("kernel.secrets.set", permission="kernel.secrets.change", audiences=ADMIN)
def set_secret(ctx: Context, data: SetSecret) -> dict[str, Any]:
    """Write-only: the response says when the secret was set, never what it is."""
    from .contracts import registry

    name = _secret_name(data.name)
    if not data.value or len(data.value) > 10_000:
        raise Invalid(fields={"value": "invalid"})
    info = registry.one("kernel.secret_store").put(ctx.container.id, name, data.value, ctx.actor.id)
    ctx.emit(SecretChanged(name=name, container=ctx.container.id, removed=False))
    return {"name": info.name, "container": info.container, "updated_at": info.updated_at}


@command("kernel.secrets.delete", permission="kernel.secrets.change", audiences=ADMIN)
def delete_secret(ctx: Context, data: SecretName) -> dict[str, Any]:
    from .contracts import registry

    name = _secret_name(data.name)
    removed = registry.one("kernel.secret_store").delete(ctx.container.id, name)
    if removed:
        ctx.emit(SecretChanged(name=name, container=ctx.container.id, removed=True))
    return {"name": name, "removed": removed}


@query("kernel.secrets.list", permission="kernel.secrets.read", audiences=ADMIN)
def list_secrets(ctx: Context) -> list[dict[str, Any]]:
    """The names of this container's secrets and when they were set. Never the values."""
    from .contracts import registry

    return [{"name": i.name, "updated_at": i.updated_at, "updated_by": i.updated_by}
            for i in registry.one("kernel.secret_store").list(ctx.container.id)]


# Delivery -----------------------------------------------------------------------------------------------------

@dataclass
class Dispatch:
    channel: str
    to: str
    subject: str
    body: str
    html: str = ""


@command("kernel.delivery.dispatch", permission="kernel.delivery.dispatch", internal=True)
def dispatch(ctx: Context, data: Dispatch) -> dict[str, Any]:
    """Send a message rendered by delivery.send(). Run by jobs, as the system actor only."""
    from .delivery import Message, channel_for

    impl = channel_for(data.channel)
    impl.send_in(ctx, Message(data.channel, data.to, data.subject, data.body, container=ctx.container.id,
                                 html=data.html))
    return {"channel": data.channel, "sent_by": impl.plugin}


@query("kernel.capabilities", permission="kernel.capabilities.read", anonymous=True)
def show_capabilities(ctx: Context) -> list[dict[str, str]]:
    """What this actor may do in this container, so a client shows only what will work. An authority package
    normally grants ``kernel.capabilities.read`` to everyone."""
    from .client import capabilities

    return capabilities(ctx)


@query("kernel.packages.list", permission="kernel.capabilities.read", anonymous=True)
def list_packages(ctx: Context) -> dict[str, Any]:
    """The packages installed, what each is for, and the category tree, for finding and grouping them.
    Versions are left out; platform staff see them with ``kernel.packages.versions``."""
    from .packages import about, installed
    from .taxonomy import TIERS, tree

    return {"packages": [about(m) for _, m in sorted(installed.items())],
            "tiers": [{"code": k, "label": v} for k, v in TIERS.items()], "categories": tree()}


@query("kernel.packages.versions", permission="kernel.packages.read", audiences=["platform"])
def package_versions(ctx: Context) -> dict[str, Any]:
    """The packages installed, with their versions and what they require."""
    from .packages import about, installed

    return {"packages": [{**about(m, version=True), "requires": dict(m.requires)}
                         for _, m in sorted(installed.items())]}


@dataclass
class DescribeOperations:
    package: str = ""


@query("kernel.operations.describe", permission="kernel.capabilities.read", anonymous=True)
def describe_operations(ctx: Context, data: DescribeOperations) -> dict[str, Any]:
    """The JSON Schema of every operation clients can call, for generated clients."""
    from .describe import describe

    return describe([data.package] if data.package else None, audience=ctx.audience or None)


@dataclass
class Person:
    id: UUID


@event("kernel.personal_data.erased")
class PersonalDataErased:
    person: UUID
    container: UUID
    erased: dict[str, int]


@query("kernel.personal_data.export", permission="kernel.personal_data.export", resource="kernel.person",
       audiences=ADMIN)
def export_personal_data(ctx: Context, data: Person) -> dict[str, Any]:
    """Everything the installed packages hold about a person in this container."""
    from .personal import personal_data

    return {"person": data.id, "container": ctx.container.id,
            "data": {item.name: item.export(ctx, data.id) for item in personal_data.all()}}


@command("kernel.personal_data.erase", permission="kernel.personal_data.erase", resource="kernel.person",
         audiences=ADMIN)
def erase_personal_data(ctx: Context, data: Person) -> dict[str, Any]:
    """Remove, for good, everything the installed packages hold about a person in this container."""
    from .personal import personal_data

    erased = {item.name: int(item.erase(ctx, data.id)) for item in personal_data.all()}
    ctx.emit(PersonalDataErased(person=data.id, container=ctx.container.id, erased=erased))
    return {"erased": erased}
