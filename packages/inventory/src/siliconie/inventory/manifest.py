"""Inventory's manifest: what a place has to offer (physical goods, digital goods and services), their variants,
prices and stock, and the digital things handed to buyers."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Choice, Manifest, Number, PersonalData, Role, Settings, Text, TypeSpec

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Store
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("inventory", [
    Text("currency", default="TZS", max_length=3, scope=CONTAINER, permission=manage.CATALOGUE,
         label="The currency new items are priced in, such as TZS"),
    Bool("refuse_when_out", default=False, scope=CONTAINER, permission=manage.CATALOGUE,
         label="Refuse to sell tracked items when the book says none are left"),
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.CATALOGUE, label="The time zone services are booked in"),
    Number("expiry_warn_days", default=30, minimum=0, maximum=365, scope=CONTAINER, permission=manage.STOCK,
           label="Days before a batch expires to warn the stock keepers"),
])

manifest = Manifest(
    name="inventory",
    summary="What a place offers: goods, digital goods and services, with variants, prices, stock and batches.",
    tier="domain",
    categories=["commerce.catalogue"],
    tags=["inventory", "stock", "products", "digital-goods", "services", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    types=[TypeSpec("inventory.item", summary="A good, digital good or service a place has"),
           TypeSpec("inventory.variant", summary="One way an item comes, with its own price and stock")],
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "authority": ">=0.1,<0.2", "storage": ">=0.1.1,<0.2", "notifications": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    events=EVENTS,
    listeners=[*notices.LISTENERS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.CATALOGUE, manage.STOCK, manage.COSTS], label="Manager"),
        Role("stock_keeper", "manage", [manage.READ, manage.STOCK], label="Stock keeper"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("inventory.grants", personal.export, personal.erase,
                                description="Digital goods handed to the person, and their name on stock records")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's items, prices and stock"),
        manage.CATALOGUE: _("Make and change the place's items, variants, prices and categories"),
        manage.STOCK: _("Receive, count, transfer and write off the place's stock"),
        manage.COSTS: _("See what the place pays for its items, and the value of its stock"),
        member.MINE: _("See and open the digital goods you were handed"),
        public.LOOK: _("See an item that is for sale"),
    },
)
