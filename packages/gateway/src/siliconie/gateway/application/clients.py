"""Client systems: the place's service accounts it lets use the gateway, each with some of the gateway's client
permissions. The gateway's authorizer allows a listed client those permissions in the place, and nothing more;
a service account's API key may narrow them further with its scopes."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.service.interface import api as service
from siliconie.kernel import ALLOW, Context, Invalid, NotFound, plugin
from siliconie.kernel.contracts import Authorizer

from ..domain.entities import Client
from .ports import now, store

CLIENT_PERMISSIONS = ("gateway.read", "gateway.collect", "gateway.pay_out", "gateway.refund")


def put(ctx: Context, account_id: UUID, permissions: list[str] | None = None, test: bool = False) -> Client:
    """Let a service account use the gateway here. A ``test`` client only ever makes test payments."""
    account = service.account(account_id)
    if account is None or account["container"] != ctx.container.id:
        raise NotFound(code="service_account_not_here")
    chosen = list(dict.fromkeys(permissions or CLIENT_PERMISSIONS))
    if any(p not in CLIENT_PERMISSIONS for p in chosen):
        raise Invalid(fields={"permissions": "unknown_gateway_permission"})
    if "gateway.read" not in chosen:
        chosen.insert(0, "gateway.read")  # a client always sees what it did
    c = Client(container_id=ctx.container.id, account_id=account_id, name=account["name"], permissions=chosen,
               added_by=ctx.actor.id if ctx.actor.is_a("person") else None, created_at=now(), test=bool(test))
    store().clients.put(c)
    return c


def remove(ctx: Context, account_id: UUID) -> None:
    if not store().clients.remove(ctx.container.id, account_id):
        raise NotFound(code="client_not_found")


def listing(ctx: Context) -> list[Client]:
    return store().clients.of_place(ctx.container.id)


@plugin("gateway.clients")
class ClientAuthorizer(Authorizer):
    """Allows a listed client system its gateway permissions in its place. No opinion otherwise."""

    def decide(self, ctx: Any, permission: str, resource: Any):
        if not ctx.actor.is_a("service") or permission not in CLIENT_PERMISSIONS:
            return None
        found = store().clients.get(ctx.container.id, ctx.actor.id)
        if found is None or permission not in found.permissions:
            return None
        account = service.account(ctx.actor.id)
        if account is None or not account["active"] or account["container"] != ctx.container.id:
            return None
        return ALLOW


PLUGINS = [ClientAuthorizer]
