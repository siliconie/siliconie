"""Trades' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Goods, Offers, Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("trades", [
    Text("currency", default="USD", scope=CONTAINER, permission=manage.WRITE, label="Currency for new trades"),
    Number("balance_days", default=30, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=365,
           label="Days after confirming that the rest is due, with no delivery date"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="trades",
    summary="Deals for goods followed stage by stage, from agreed to delivered and paid, billed and taken from a lot.",
    tier="supporting",
    categories=["sectors.agriculture", "commerce.billing"],
    tags=["trades", "commodities", "purchase-orders", "incoterms", "minerals", "b2b"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "billing": ">=0.1.8,<0.2"},
    integrations=[Integration("lots", "siliconie.trades.infrastructure.lotting", ">=0.1,<0.2"),
                  Integration("quotes", "siliconie.trades.infrastructure.quoting", ">=0.1,<0.2"),
                  Integration("notifications", "siliconie.trades.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Goods, Offers],
    plugins=[DjangoStore],
    listeners=[*listening.LISTENERS],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("trade_desk", "manage", manage.PERMISSIONS, label="Runs trades"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See trades"),
                       manage.WRITE: _("Set up trades and move them through their stages"),
                       member.BUY: _("Order, receive and dispute trades")},
)
