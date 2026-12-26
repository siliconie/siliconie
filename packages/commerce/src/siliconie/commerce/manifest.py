"""Commerce's manifest: selling what places offer. Carts; one order per place per checkout, paid through billing;
fulfilment by line (handed over, done, collected or delivered); returns, refunds and reviews."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, Number, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Discounts, Offer, Shipping, Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .infrastructure.variants import Variants
from .interface import jobs, manage, member, public
from .domain.entities import ORDER
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("commerce", [
    Number("hold_minutes", default=30, minimum=5, maximum=1440, scope=CONTAINER, permission=manage.SELL,
           label="Minutes an order holds its stock while the buyer pays"),
    Number("pay_for_me_days", default=3, minimum=1, maximum=7, scope=CONTAINER, permission=manage.SELL,
           label="Days an order holds its stock while others pay for it with Pay For Me"),
    Number("return_days", default=7, minimum=0, maximum=365, scope=CONTAINER, permission=manage.SELL,
           label="Days after receiving something a buyer may ask to return it (0: no returns)"),
    Bool("pickup", default=True, scope=CONTAINER, permission=manage.SELL,
         label="Buyers may collect their goods"),
    Bool("delivery", default=True, scope=CONTAINER, permission=manage.SELL,
         label="Buyers may have their goods delivered, where delivery is set up"),
])

manifest = Manifest(
    name="commerce",
    summary="Selling: carts, one order per place, payment through billing, fulfilment, returns, refunds and reviews.",
    tier="domain",
    categories=["commerce.orders"],
    tags=["checkout", "fulfilment", "returns", "reviews", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "authority": ">=0.1,<0.2", "inventory": ">=0.1.6,<0.2", "billing": ">=0.1.8,<0.2",
              "notifications": ">=0.1,<0.2", "geo": ">=0.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    events=EVENTS,
    listeners=[*listening.LISTENERS],
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    settings=settings,
    contracts=[Store, Shipping, Offer, Discounts],
    plugins=[DjangoStore, Variants],
    implements={"inventory.variant": ["commerce.offer"]},
    integrations=[Integration("subscriptions", "siliconie.commerce.infrastructure.plans", ">=0.1.2,<0.2",
                              implements={"subscriptions.plan": ["commerce.offer"]}),
                  Integration("thread", "siliconie.commerce.infrastructure.talking", ">=0.1.5,<0.2",
                              implements={ORDER: ["thread.subject"]})],
    types=[TypeSpec(ORDER, summary="An order placed with a place, which its buyer and staff can talk about")],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("seller", "manage", manage.PERMISSIONS, label="Seller"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("commerce.orders", personal.export, personal.erase,
                                description="Orders placed, the cart, and reviews written")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.BUY: _("Buy: keep a cart, place and follow orders, return things and review them"),
        manage.SELL: _("See and fulfil the place's orders, decide returns and record refunds"),
        public.LOOK: _("See what buyers said about an item"),
    },
)
