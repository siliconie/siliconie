"""Credit's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal, repaying
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.booking import Repayments
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="credit",
    summary="Customers who buy now and pay later: their limits, what they owe, and paying it back, kept in the books.",
    tier="domain",
    categories=["finance.accounting", "commerce.billing"],
    tags=["credit", "receivables", "debt"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1,<0.2", "finance": ">=0.1.2,<0.2"},
    integrations=[Integration("notifications", "siliconie.credit.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    listeners=[*repaying.LISTENERS, *personal.LISTENERS],
    contracts=[Store],
    plugins=[DjangoStore, Repayments],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("cashier", "manage", [manage.READ, manage.CUSTOMERS, manage.CHARGE, manage.RECORD, manage.COLLECT],
             label="Cashier"),
        Role("accountant", "manage", [manage.READ, manage.RECORD, manage.CORRECT], label="Accountant"),
        Role("member", "member", member.PERMISSIONS, label="Member"),
    ],
    personal_data=[PersonalData("credit.customers", personal.export, personal.forget,
                                description="What the person owes places they are linked to, and credit they "
                                            "recorded for a place. Forgetting unlinks them; what is owed stays.")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See customers, what they owe and their history"),
        manage.CUSTOMERS: _("Add and change customers"),
        manage.CHARGE: _("Sell on credit"),
        manage.RECORD: _("Record payments made at the place"),
        manage.COLLECT: _("Ask customers to pay on their phone"),
        manage.LIMITS: _("Set credit limits, and freeze credit"),
        manage.CORRECT: _("Adjust what is owed, undo mistakes and send payments back"),
        member.MINE: _("See and pay what one owes places"),
    },
)
