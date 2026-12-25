"""Groups' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import People, Store
from .infrastructure.store import DjangoStore, PlaceMembers
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("groups", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="groups",
    summary="Small groups inside a place, with leaders, joining, meetings, attendance and who keeps missing.",
    tier="supporting",
    categories=["work.scheduling"],
    tags=["groups", "cells", "choirs", "youth", "committees", "clubs", "attendance"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.groups.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, People],
    plugins=[DjangoStore, PlaceMembers],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("groups_coordinator", "manage", manage.PERMISSIONS, label="Runs groups"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See groups, their people and meetings"),
                       manage.WRITE: _("Set up groups, their people and meetings"),
                       member.TAKE_PART: _("Join groups, and lead the ones you lead")},
)
