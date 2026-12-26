"""Inspections' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Members, Store
from .infrastructure.store import DjangoStore, PlaceMembers
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("inspections", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone due days are counted in"),
])

manifest = Manifest(
    name="inspections",
    summary="Checklists and inspections against them, scored, with actions for what failed.",
    tier="supporting",
    categories=["work.forms", "compliance.audit"],
    tags=["construction", "checklists", "safety", "quality", "corrective-actions"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.inspections.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("sitelogs", "siliconie.inspections.infrastructure.siting", ">=0.1.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Members],
    plugins=[DjangoStore, PlaceMembers],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("inspector", "manage", [manage.READ, manage.INSPECT, manage.FOLLOW], label="Inspector"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See checklists, inspections and actions"),
                       manage.INSPECT: _("Carry out inspections"),
                       manage.FOLLOW: _("Give out, finish and verify actions"),
                       manage.SETUP: _("Set up checklists"),
                       member.MINE: _("See and finish one's own actions")},
)
