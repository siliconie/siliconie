"""Cash count's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Destination, Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("cashcount", [
    Number("signoffs", default=2, scope=CONTAINER, permission=manage.VOID, minimum=1, maximum=3,
           label="How many people other than the counter sign a sheet off"),
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.VOID, label="The currency counted"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.VOID,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="cashcount",
    summary="Count sheets for cash collected, signed off by people other than the counter before they post.",
    tier="supporting",
    categories=["finance.accounting"],
    tags=["cash", "counting", "offerings", "sign-off", "controls", "treasury"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.cashcount.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Destination],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("cash_counter", "manage", [manage.READ, manage.COUNT], label="Counts cash"),
        Role("cash_signer", "manage", [manage.READ, manage.SIGN], label="Signs counts off"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See count sheets"),
                       manage.COUNT: _("Count cash onto sheets"),
                       manage.SIGN: _("Sign count sheets off or send them back"),
                       manage.VOID: _("Void count sheets and set how many sign-offs they need")},
)
