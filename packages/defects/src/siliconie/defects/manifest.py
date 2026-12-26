"""Defects' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Members, Store
from .infrastructure.store import DjangoStore, PlaceMembers
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("defects", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone due days and liability periods are counted in"),
])

manifest = Manifest(
    name="defects",
    summary="Snag lists: defects raised, fixed, checked by someone else, and the liability period after handover.",
    tier="supporting",
    categories=["work.tasks", "compliance.audit"],
    tags=["construction", "snagging", "handover", "maintenance", "facilities"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.defects.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("sitelogs", "siliconie.defects.infrastructure.siting", ">=0.1.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Members],
    plugins=[DjangoStore, PlaceMembers],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("defects_clerk", "manage", [manage.READ, manage.HANDLE], label="Runs the snag list"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See defects and liability periods"),
                       manage.HANDLE: _("Raise, give out, check and withdraw defects"),
                       manage.SETUP: _("Set liability periods"),
                       member.MINE: _("Raise defects, and fix or dispute one's own")},
)
