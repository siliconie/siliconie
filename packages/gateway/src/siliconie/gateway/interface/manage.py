"""The gateway for a place's administrators (``manage``): its client systems, every client's transactions, and the
callbacks sent about them. A client is one of the place's service accounts (``service.account.*``), added
here; it calls with that account's API key. The callback URL and signing secret are the settings ``gateway.*``."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query


from ..application import clients, deliveries, transactions
from . import shapes

MANAGE = ["manage"]
READ = "gateway.place.read"
MANAGE_PERMISSION = "gateway.manage"
SEND = "gateway.delivery.send"  # the job's own: no role grants it
PERMISSIONS = [READ, MANAGE_PERMISSION]


@query("gateway.client.list", permission=READ, audiences=MANAGE)
def client_list(ctx: Context) -> dict[str, Any]:
    """The service accounts that may use the gateway here, and what each may do."""
    return {"items": [shapes.client(c) for c in clients.listing(ctx)]}


@dataclass
class NewClient:
    service_account: UUID  # one of this place's service accounts
    permissions: list[str] = field(default_factory=list)  # of gateway.collect, .pay_out, .refund; empty: all
    test: bool = False  # a test client: its payments move no money


@command("gateway.client.put", permission=MANAGE_PERMISSION, audiences=MANAGE)
def client_put(ctx: Context, data: NewClient) -> dict[str, Any]:
    """Let a service account use the gateway here, or change what it may do. A test client's payments go to a
    sandbox provider and move no money."""
    return shapes.client(clients.put(ctx, data.service_account, data.permissions or None, data.test))


@dataclass
class Account:
    service_account: UUID


@command("gateway.client.remove", permission=MANAGE_PERMISSION, audiences=MANAGE)
def client_remove(ctx: Context, data: Account) -> dict[str, Any]:
    """Stop a service account using the gateway here. Its transactions stay."""
    clients.remove(ctx, data.service_account)
    return {"removed": data.service_account}


@dataclass
class Transactions(Page):
    client: UUID | None = None
    test: bool | None = None  # only test ones, or only real ones; empty: both


@query("gateway.transaction.list", permission=READ, audiences=MANAGE)
def transaction_list(ctx: Context, data: Transactions) -> dict[str, Any]:
    """Every client's transactions here, newest first."""
    return page_of(ctx, lambda before, limit: transactions.page(ctx, before, limit, data.client, data.test), data,
                   lambda t: shapes.transaction(*transactions.view(ctx, t)))


@dataclass
class Deliveries(Page):
    status: str | None = None  # pending, delivered, failed or skipped


@query("gateway.delivery.list", permission=READ, audiences=MANAGE)
def delivery_list(ctx: Context, data: Deliveries) -> dict[str, Any]:
    """The callbacks sent to clients, newest first, and how they were answered."""
    return page_of(ctx, lambda before, limit: deliveries.page(ctx, before, limit, data.status), data,
                   shapes.delivery)


@dataclass
class One:
    id: UUID


@command("gateway.delivery.resend", permission=MANAGE_PERMISSION, audiences=MANAGE)
def resend(ctx: Context, data: One) -> dict[str, Any]:
    """Send a callback that failed or was skipped again."""
    return shapes.delivery(deliveries.resend(ctx, data.id))


@command("gateway.delivery.send", permission=SEND, internal=True)
def send(ctx: Context, data: One) -> dict[str, Any]:
    """One attempt to deliver a callback."""
    d = deliveries.send(ctx, data.id, shapes.for_client)
    return {"status": d.status if d else None}



@command("gateway.secret.make", permission=MANAGE_PERMISSION, audiences=MANAGE)
def secret_make(ctx: Context) -> dict[str, Any]:
    """Make a new secret that callbacks here are signed with, replacing any before, and answer it this once: give it
    to the outside system, which checks each callback's signature with it. It is never shown again."""
    return deliveries.make_secret(ctx)


@query("gateway.secret.show", permission=READ, audiences=MANAGE)
def secret_show(ctx: Context) -> dict[str, Any]:
    """Whether callbacks here are signed (``set``), and when this place last made its secret; never the secret."""
    return deliveries.secret_state(ctx)


OPERATIONS = [client_list, client_put, client_remove, transaction_list, delivery_list, resend, send, secret_make,
              secret_show]
