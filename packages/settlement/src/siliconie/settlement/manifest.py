"""Settlement's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application import ledger
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="settlement",
    summary="What places owe each other, from cash on delivery, fees and claims, netted and paid out.",
    tier="supporting",
    categories=["payments.payouts"],
    tags=["balances", "cash-on-delivery", "netting"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "payments": ">=0.1.7,<0.2"},
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    listeners=ledger.LISTENERS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See what the place owes other places and is owed"),
                       manage.PAY: _("Pay other places what the place owes them")},
)
