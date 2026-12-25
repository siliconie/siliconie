"""Kitchen's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Dishes, Store
from .infrastructure.store import DjangoStore, RecipeDishes
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("kitchen", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.FIGURES,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="kitchen",
    summary="Kitchen orders from new to served, for dining in, takeaway or delivery, and the day's takings and margin.",
    tier="supporting",
    categories=["sectors.hospitality"],
    tags=["kitchen", "orders", "restaurants", "takeaway", "tables", "cafes"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "recipes": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.kitchen.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Dishes],
    plugins=[DjangoStore, RecipeDishes],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("waiter", "manage", [manage.READ, manage.TAKE], label="Waiter"),
        Role("cook", "manage", [manage.READ, manage.COOK], label="Cook"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the kitchen's orders"),
                       manage.TAKE: _("Take orders and record payment"),
                       manage.COOK: _("Move orders through the kitchen"),
                       manage.FIGURES: _("See the day's takings and margin")},
)
