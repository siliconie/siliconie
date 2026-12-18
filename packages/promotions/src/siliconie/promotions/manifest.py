"""Promotions' manifest: what places take off their prices, and where it is priced in."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="promotions",
    summary="Sales, discount codes, bundle prices and free delivery, with limits on uses.",
    tier="domain",
    categories=["customers.marketing", "commerce.orders"],
    tags=["discounts", "codes", "sales", "bundles", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.LOOK],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    integrations=[Integration("commerce", "siliconie.promotions.infrastructure.selling", ">=0.1.6,<0.2")],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("seller", "manage", manage.PERMISSIONS, label="Seller"),
    ],
    personal_data=[PersonalData("promotions.used", personal.export, personal.erase,
                                description="Promotions the person used")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.MANAGE_PROMOTIONS: _("Run the place's sales, codes and other promotions"),
                       public.LOOK: _("See a place's sales")},
)
