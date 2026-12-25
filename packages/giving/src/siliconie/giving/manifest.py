"""Giving's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Checkout, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("giving", [
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.WRITE, label="The currency gifts are in"),
    Text("receipt_prefix", default="R", scope=CONTAINER, permission=manage.WRITE,
         label="Receipt numbers start with this, such as R-2026-00001"),
    Text("statement_prefix", default="GS", scope=CONTAINER, permission=manage.WRITE,
         label="Statement numbers start with this"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="giving",
    summary="Funds people give to, gifts recorded or given online with receipts, pledges and yearly statements.",
    tier="supporting",
    categories=["commerce.billing", "payments"],
    tags=["giving", "donations", "tithes", "offerings", "pledges", "receipts", "churches", "charities"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("payments", "siliconie.giving.infrastructure.paying", ">=0.1.17,<0.2"),
                  Integration("notifications", "siliconie.giving.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("cashcount", "siliconie.giving.infrastructure.counting", ">=0.1,<0.2"),
                  Integration("remittances", "siliconie.giving.infrastructure.remitting", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Checkout],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("giving_treasurer", "manage", manage.PERMISSIONS, label="Treasurer"),
        Role("giving_recorder", "manage", [manage.READ, manage.RECORD], label="Records gifts"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See funds, gifts, givers and statements"),
                       manage.WRITE: _("Set up funds, void gifts and issue statements"),
                       manage.RECORD: _("Record gifts and pledges"),
                       member.GIVE: _("Give and pledge")},
)
