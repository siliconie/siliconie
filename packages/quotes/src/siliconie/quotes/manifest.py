"""Quotes' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("quotes", [
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.WRITE, label="Currency for new quotes"),
    Number("valid_days", default=14, scope=CONTAINER, permission=manage.WRITE, minimum=1, maximum=365,
           label="Days a quote stays open when no last day is given"),
    Number("balance_days", default=14, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=365,
           label="Days after accepting that the rest is due"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="quotes",
    summary="Requests for a price, priced quotes valid until a day, and accepting them billed through billing.",
    tier="supporting",
    categories=["commerce.billing"],
    tags=["quotes", "quotations", "rfq", "estimates", "deposits", "b2b"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "billing": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.quotes.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    listeners=[*listening.LISTENERS],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("quoting_clerk", "manage", manage.PERMISSIONS, label="Writes quotes"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See requests and quotes"),
                       manage.WRITE: _("Write, send and withdraw quotes"),
                       member.ASK: _("Ask places for prices and answer their quotes")},
)
