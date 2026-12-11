"""Finding and using the providers installed: which one keeps new files here, and in what order they are tried.

Storage knows no provider by name. A provider package registers a plug-in of ``storage.provider`` (see
``ports.Provider``). New files go to the first provider ready in the order the setting ``storage.providers``
gives, which a place may set for itself, such as ``["s3_store", "local_disk"]``; with no choice, every provider
installed, in the order they are installed. A file stays with the provider that took it.
"""
from __future__ import annotations

import io
import logging
from typing import Any

from siliconie.kernel import ConfigurationError, Context, Invalid, NotFound, new_id

from ..domain import rules
from .ports import Missing, NotSetUp, Provider, providers

log = logging.getLogger("siliconie.storage")

PROVIDERS = "storage.providers"


def package_of(provider: Provider) -> str:
    """The package a provider comes from: ``siliconie.s3_store.infrastructure…`` is ``s3_store``."""
    parts = type(provider).__module__.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == "siliconie" else parts[0]


def chosen(ctx: Context) -> list[str] | None:
    value = ctx.settings(PROVIDERS)
    return [str(v) for v in value] if isinstance(value, list) and value else None


def route(ctx: Context) -> list[str]:
    """The providers new files go to here, in the order they are tried."""
    return rules.route(list(providers()), chosen(ctx))


def is_ready(ctx: Context, provider: Provider) -> bool:
    try:
        return bool(provider.ready(ctx))
    except Exception:  # a provider that cannot even tell is not ready
        log.warning("the storage provider %s could not tell whether it is ready", provider.plugin, exc_info=True)
        return False


def writer(ctx: Context) -> tuple[str, Provider]:
    """The provider that keeps a new file here: the first one ready."""
    found = providers()
    for name in route(ctx):
        if is_ready(ctx, found[name]):
            return name, found[name]
    raise ConfigurationError("no storage provider is ready here")


def overview(ctx: Context) -> dict[str, Any]:
    """Every provider installed, whether it is set up here, and the order new files go to them."""
    order = route(ctx)
    items = [{"name": name, "package": package_of(p), "label": str(p.label or name), "regions": list(p.regions),
              "direct": p.direct, "ready": is_ready(ctx, p),
              "position": order.index(name) + 1 if name in order else None}
             for name, p in providers().items()]
    return {"items": items, "chosen": chosen(ctx), "route": order}


def test(ctx: Context, name: str) -> dict[str, Any]:
    """Keep a few bytes with one provider, read them back and remove them."""
    provider = providers().get(name)
    if provider is None:
        raise NotFound(code="storage_provider_not_found")
    if not is_ready(ctx, provider):
        raise Invalid(fields={"provider": "not_set_up"})
    key = f"{ctx.container.id}/tests/{new_id()}"
    body = b"Siliconie storage test\n"
    try:
        provider.put(ctx, key, io.BytesIO(body), "text/plain", len(body))
        stream = provider.open(ctx, key)
        try:
            back = stream.read()
        finally:
            stream.close()
    except (NotSetUp, Missing):
        raise Invalid(fields={"provider": "not_set_up"}) from None
    except Exception as exc:
        log.warning("the storage provider %s failed its test", name, exc_info=True)
        raise Invalid(fields={"provider": "test_failed"}) from exc
    finally:
        try:
            provider.delete(ctx, key)
        except Exception:
            log.warning("the storage provider %s kept its test bytes", name)
    if back != body:
        raise Invalid(fields={"provider": "test_failed"})
    return {"provider": name, "direct": provider.direct, "size": len(body)}
