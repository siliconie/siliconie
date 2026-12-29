"""Payments' manifest: money taken in, paid out and refunded, through the payment providers installed."""
from dataclasses import dataclass
from typing import Any

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, PLATFORM, Bool, Integration, Json, Manifest, PersonalData, Role, Settings, Text

from . import __version__
from .application import events, personal
from .application.ports import Gate, Provider, Store
from .domain.rules import check_rules
from .infrastructure.bridge import Callbacks
from .infrastructure.store import DjangoStore
from .interface import ledger, manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES



@dataclass(frozen=True, kw_only=True)
class Routes(Json):
    """Provider rules, checked when they are saved (see ``rules.check_rules``)."""

    def clean(self, value: Any) -> Any:
        return check_rules(super().clean(value))


settings = Settings("payments", [
    Json("providers", default=[], scope=CONTAINER, permission=manage.LIMITS,
         label='Which providers carry payments, in the order they are tried, such as ["azampay"]. '
               "Empty: every provider installed."),
    Routes("routes", default=[], scope=CONTAINER, permission=manage.LIMITS,
           label="Which providers carry which payments: rules by purpose, kind and method, the most specific first. "
                 "A business's own rules come before the platform's."),
    Bool("sandbox", default=True, scope=CONTAINER, permission=manage.LIMITS,
         label="Take test payments here, which move no money, through a sandbox provider such as testpay."),
    Bool("tell_owners", default=True, scope=CONTAINER, permission=manage.LIMITS,
         label="Tell the place's owners on their phone each time money comes in."),
    Text("currency", default="TZS", scope=CONTAINER, max_length=3, permission=manage.LIMITS,
         label="The currency payments are in when none is given, such as TZS."),
    Bool("payouts_unheld", default=False, scope=PLATFORM, permission=manage.LIMITS,
         label="Places whose money the platform does not hold may still send payouts through the providers the "
               "platform set up (from the platform's own accounts, with no balance to draw on)."),
])

manifest = Manifest(
    name="payments",
    summary="Money taken in, paid out and refunded through the installed providers, with a ledger of money held.",
    tier="supporting",
    categories=["payments", "payments.mobile_money", "payments.payouts"],
    tags=["webhooks", "ledger"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS, *ledger.OPERATIONS],
    events=events.ALL,
    listeners=personal.LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, manage.LIMITS, *platform.PERMISSIONS,
                 *ledger.PERMISSIONS, *manage.INTERNAL],
    settings=settings,
    contracts=[Store, Provider, Gate],
    plugins=[DjangoStore, Callbacks],
    integrations=[Integration("notifications", "siliconie.payments.infrastructure.notices", ">=0.1,<0.2")],
    personal_data=[
        PersonalData("payments.payments", personal.export, personal.erase,
                     "The payments a person made or received: amounts, dates and the number used. A place keeps "
                     "its payments as records, so erasing forgets the person and their number, not the amounts."),
    ],
    roles=[
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("owner", "manage", [*manage.PERMISSIONS, manage.LIMITS], label="Owner"),
        Role("manager", "manage", [manage.READ, manage.COLLECT, manage.BALANCE], label="Manager"),
        Role("treasurer", "platform", [*ledger.PERMISSIONS, *platform.PERMISSIONS], label="Treasurer"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.OWN: _("See the payments you made or received"),
        manage.READ: _("See every payment here"),
        manage.COLLECT: _("Ask people to pay this place"),
        manage.PAY_OUT: _("Send money from this place"),
        manage.REFUND: _("Give money back from payments this place received"),
        manage.LIMITS: _("Choose the payment providers and currency used here"),
        manage.BALANCE: _("See what the platform holds for this place"),
        platform.PROVIDERS: _("See the payment providers, and whether they are set up"),
        platform.READ: _("See every place's payments and the payments report"),
        platform.MANAGE: _("Ask a provider again about a payment, give money back for a place, and make a test "
                           "payment"),
        ledger.READ: _("See the ledger: balances, float and postings"),
        ledger.MANAGE: _("Hold places' money, set fees, record float, move money between balances and release "
                         "suspense"),
    },
)
