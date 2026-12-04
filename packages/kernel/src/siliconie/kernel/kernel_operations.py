"""The kernel's own operations: changing and showing settings."""
from __future__ import annotations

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
    r = explain(key, ctx.container)
    return {"key": r.key, "value": r.value, "source": r.source, "locked_by": r.locked_by,
            "locked_here": r.locked_by == ctx.container.id}


def _check_change(ctx: Context, key: str):
    from .models import SettingValue

    setting = _setting(key)
    if setting.permission:
        authorize(ctx, setting.permission)
    if setting.scope == PLATFORM and not ctx.container.is_root:
        raise Invalid("This setting can only be set for the whole platform.", fields={"key": "platform_only"})
    if SettingValue.objects.filter(key=key, container_id__in=ctx.container.path[:-1], locked=True).exists():
        raise Forbidden("A container above this one has locked this setting.", code="setting_locked")
    return setting


@command("kernel.settings.set", permission="kernel.settings.change")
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


@command("kernel.settings.unset", permission="kernel.settings.change")
def unset_setting(ctx: Context, data: UnsetSetting) -> dict[str, Any]:
    from .models import SettingValue

    _check_change(ctx, data.key)
    deleted, _ = SettingValue.objects.filter(container_id=ctx.container.id, key=data.key).delete()
    if deleted:
        changed(data.key)
        ctx.emit(SettingChanged(key=data.key, container=ctx.container.id, locked=False))
    return _view(data.key, ctx)


@query("kernel.settings.show", permission="kernel.settings.read")
def show_settings(ctx: Context, data: ShowSettings) -> list[dict[str, Any]]:
    return [_view(key, ctx) for key in declared.keys(data.prefix)]
