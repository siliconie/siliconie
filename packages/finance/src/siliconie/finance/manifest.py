"""Finance's manifest: a place's books by double entry, with money in, out and back through payments."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Json, Manifest, PersonalData, Role, Settings, Text

from . import __version__
from .application import booking, personal
from .application.ports import Purpose, Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("finance", [
    Text("currency", default="TZS", scope=CONTAINER, max_length=3, permission=manage.ACCOUNTS,
         label="The currency a place's book is kept in, fixed when the book opens, such as TZS."),
    Json("purpose_accounts", default={}, scope=CONTAINER, permission=manage.ACCOUNTS,
         label='The account each payment purpose is booked to, by code, such as {"school.fee": "4200"}. '
               "Others: sales for money in, payments sent for money out, refunds given for refunds."),
])

manifest = Manifest(
    name="finance",
    summary="A place's books by double entry: accounts, journal, money in, out and back through payments, reports.",
    tier="domain",
    categories=["finance.accounting", "commerce.billing"],
    tags=["double-entry", "ledger"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1,<0.2"},
    commands=manage.OPERATIONS,
    listeners=[*booking.LISTENERS, *personal.LISTENERS],
    permissions=manage.PERMISSIONS,
    settings=settings,
    contracts=[Store, Purpose],
    plugins=[DjangoStore],
    personal_data=[
        PersonalData("finance.entries", personal.export, personal.erase,
                     "The journal entries a person posted. A place keeps its books, so erasing forgets who posted "
                     "them, not the entries."),
    ],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.POST, manage.COLLECT], label="Manager"),
        Role("accountant", "manage", [manage.READ, manage.POST, manage.ACCOUNTS], label="Accountant"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the books: accounts, entries and reports"),
        manage.POST: _("Post entries, and record money that came in or went out"),
        manage.ACCOUNTS: _("Change the chart of accounts and the book's settings"),
        manage.COLLECT: _("Ask people to pay, through payments"),
        manage.PAY_OUT: _("Send money, through payments"),
        manage.REFUND: _("Give money back, through payments"),
    },
)
