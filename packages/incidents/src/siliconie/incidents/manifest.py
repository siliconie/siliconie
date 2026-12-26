"""Incidents' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Members, Store
from .infrastructure.store import DjangoStore, PlaceMembers
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("incidents", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.HANDLE,
         label="Time zone incidents are dated in"),
    Number("report_after_days", default=3, minimum=0, maximum=60, scope=CONTAINER, permission=manage.HANDLE,
            label="Days off work after which an injury must be reported to the authorities"),
])

manifest = Manifest(
    name="incidents",
    summary="Accidents and near misses: reported, investigated, followed up, and reported to the authorities.",
    tier="supporting",
    categories=["compliance.audit"],
    tags=["construction", "safety", "near-miss", "investigation", "corrective-actions"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.incidents.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Members],
    plugins=[DjangoStore, PlaceMembers],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("safety_officer", "manage", manage.PERMISSIONS, label="Safety officer"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See incidents and their figures"),
                       manage.HANDLE: _("Investigate, follow up and close incidents"),
                       member.MINE: _("Report incidents and finish one's own actions")},
)
