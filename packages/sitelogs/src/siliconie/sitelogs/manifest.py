"""Sitelogs' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import AboutSite, Members, Store
from .infrastructure.store import DjangoStore, PlaceMembers
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("sitelogs", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone a site's day is counted in"),
])

manifest = Manifest(
    name="sitelogs",
    summary="A daily diary for each site: weather, workforce, equipment, work, deliveries and delays, signed and "
            "countersigned.",
    tier="supporting",
    categories=["work.workflow", "compliance.audit"],
    tags=["construction", "site-diary", "daily-log", "workforce", "field-work"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.sitelogs.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Members, AboutSite],
    plugins=[DjangoStore, PlaceMembers],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("site_manager", "manage", [manage.READ, manage.WRITE], label="Site manager"),
        Role("supervisor", "manage", [manage.READ, manage.REVIEW], label="Supervisor"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See sites and their logs"),
                       manage.WRITE: _("Write and sign site logs"),
                       manage.REVIEW: _("Countersign or send back site logs"),
                       manage.SETUP: _("Set up sites")},
)
