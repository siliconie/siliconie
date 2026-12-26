"""Maternity's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Health, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("maternity", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.CARE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="maternity",
    summary="Maternity: pregnancies, antenatal contacts with warning signs, deliveries and newborns' first records.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["maternity", "antenatal", "deliveries", "midwifery", "clinics", "hospitals"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.2,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Health],
    plugins=[DjangoStore, FromHealth],
    settings=settings,
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", manage.PERMISSIONS, label="Clinician"),
        Role("nurse", "manage", manage.PERMISSIONS, label="Nurse"),
        Role("receptionist", "manage", [manage.READ], label="Receptionist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See who is due and the maternity figures"),
                       manage.CARE: _("Open pregnancies, record contacts, deliveries and losses"),
                       member.MINE: _("See one's own pregnancy")},
)
