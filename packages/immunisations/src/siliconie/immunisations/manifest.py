"""Immunisations' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.ports import Health, Reminders, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("immunisations", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="immunisations",
    summary="Immunisations: a vaccine schedule, doses given, each patient's card, who is due, and reminders.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["immunisations", "vaccines", "child-health", "clinics", "hospitals"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.2,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    contracts=[Store, Health, Reminders],
    plugins=[DjangoStore, FromHealth],
    integrations=[Integration("notifications", "siliconie.immunisations.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", [manage.READ, manage.GIVE], label="Clinician"),
        Role("nurse", "manage", [manage.READ, manage.GIVE], label="Nurse"),
        Role("receptionist", "manage", [manage.READ], label="Receptionist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See immunisation cards, who is due and the figures"),
                       manage.GIVE: _("Put patients on the schedule, give and void doses"),
                       manage.SETUP: _("Set up the vaccine schedule"),
                       member.MINE: _("See one's own immunisation card")},
)
