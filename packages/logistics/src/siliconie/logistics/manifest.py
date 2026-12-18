"""Logistics' manifest: delivery. Carriers with zones and rates, drivers and vehicles; shipments kept by a shop's
own riders, offered to a carrier or claimed from the open pool; tracking by code and proof of delivery. Addresses
and areas are geo's; steps and where a driver is are kept by tracking, which follows shipments as subjects."""
from django.utils.translation import gettext_lazy as _

from typing import Any

from siliconie.kernel import (CONTAINER, Integration, Invalid, Json, Manifest, PersonalData, Role, Settings, Text,
                              TypeSpec)

from siliconie.geo.interface import api as geo

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Store
from .infrastructure import claiming, listening
from .infrastructure.claiming import ShipmentClaims
from .infrastructure.following import Shipments
from .infrastructure.store import DjangoStore
from .interface import manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

class Address(Json):
    """An address, checked by geo; empty for none."""

    def clean(self, value: Any) -> Any:
        if not value:
            return {}
        try:
            return geo.address(value, "address")
        except Invalid:
            raise ValueError("invalid_address") from None


settings = Settings("logistics", [
    Text("carrier", default="", scope=CONTAINER, permission=manage.SHIP,
         label="The carrier that delivers the place's goods (a listed carrier's place); empty for its own riders"),
    Address("send_from", default={}, scope=CONTAINER, permission=manage.SHIP,
            label="Where the place's goods are picked up (an address); its name alone when empty"),
])

manifest = Manifest(
    name="logistics",
    summary="Delivery: carriers, zones and rates, drivers, shipments offered, claimed or assigned, tracking and proof.",
    tier="domain",
    categories=["commerce.orders", "sectors.transport"],
    tags=["delivery", "shipments", "tracking", "drivers", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "authority": ">=0.1,<0.2", "notifications": ">=0.1,<0.2", "geo": ">=0.1,<0.2",
              "tracking": ">=0.1.1,<0.2", "assets": ">=0.1,<0.2", "roster": ">=0.1,<0.2", "pricing": ">=0.1.1,<0.2",
              "documents": ">=0.1,<0.2", "routing": ">=0.1,<0.2", "settlement": ">=0.1,<0.2",
              "claims": ">=0.1,<0.2"},
    types=[TypeSpec("logistics.shipment", summary="Goods on their way from a place to someone")],
    implements={"logistics.shipment": ["tracking.subject", "claims.subject"]},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS],
    events=EVENTS,
    listeners=[*listening.LISTENERS, *claiming.LISTENERS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.LOOK],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore, Shipments, ShipmentClaims],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("dispatcher", "manage", [manage.DISPATCH], label="Dispatcher"),
        Role("seller", "manage", [manage.SHIP], label="Seller"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    integrations=[Integration("commerce", "siliconie.logistics.infrastructure.selling", ">=0.1,<0.2")],
    personal_data=[PersonalData("logistics.deliveries", personal.export, personal.erase,
                                description="Deliveries made to the person, and their work as a driver")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.SHIP: _("Send goods and follow them"),
        manage.DISPATCH: _("Run the place's deliveries: zones, drivers, vehicles, taking and assigning shipments"),
        member.DRIVE: _("Drive: see and move the deliveries given to you"),
        member.RECEIVE: _("Follow what is being delivered to you"),
        public.LOOK: _("Track a delivery by its code, and see carriers"),
    },
)
