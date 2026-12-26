"""Wards' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Health, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("wards", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone nights and days are counted in"),
])

manifest = Manifest(
    name="wards",
    summary="Wards and beds: admitting a patient from a visit, moving beds, ward rounds, discharge and bed charges.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["wards", "beds", "admissions", "inpatients", "clinics", "hospitals"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.1,<0.2", "visits": ">=0.1.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Health],
    plugins=[DjangoStore, FromHealth],
    settings=settings,
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", [manage.READ, manage.ADMIT], label="Clinician"),
        Role("nurse", "manage", [manage.READ, manage.ADMIT], label="Nurse"),
        Role("receptionist", "manage", [manage.READ], label="Receptionist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the ward board, census and bed charges"),
                       manage.ADMIT: _("Admit, move, write ward rounds and discharge"),
                       manage.SETUP: _("Keep the wards and beds"),
                       member.MINE: _("See one's own hospital stays")},
)
