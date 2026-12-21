"""Pos's manifest: the root wiring that brings its four layers together."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Integration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal, selling
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("pos", [
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.VOID, label="The place's time zone: which day a sale falls on in the takings"),
])

manifest = Manifest(
    name="pos",
    summary="The till: sales priced from inventory, paid in cash, by mobile money or on credit, kept in the books.",
    tier="domain",
    categories=["commerce.orders", "finance.accounting"],
    tags=["pos", "till", "retail", "sales"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1,<0.2", "finance": ">=0.1.2,<0.2", "inventory": ">=0.1.9,<0.2",
              "credit": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.pos.infrastructure.notices", ">=0.1,<0.2")],
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    listeners=[*selling.LISTENERS, *personal.LISTENERS],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("cashier", "manage", [manage.READ, manage.SELL], label="Cashier"),
    ],
    personal_data=[PersonalData("pos.sales", personal.export, personal.forget,
                                description="Sales the person rang up or voided. Forgetting keeps the sales.")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's sales and takings"),
        manage.SELL: _("Ring up sales at the till"),
        manage.VOID: _("Void sales, and set the till's time zone"),
    },
)
