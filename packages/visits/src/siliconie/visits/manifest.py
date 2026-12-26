"""Visits' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Bookings, Patients, Store
from .infrastructure.store import DjangoStore, FromPatients
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="visits",
    summary="A patient's visit: the queue, triage with vital signs, the clinician's notes and ICD-10 diagnoses, "
            "discharge.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["visits", "clinics", "hospitals", "triage", "vital-signs", "diagnoses", "icd-10", "queue"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    integrations=[Integration("bookings", "siliconie.visits.infrastructure.booking", ">=0.1.1,<0.2")],
    contracts=[Store, Patients, Bookings],
    plugins=[DjangoStore, FromPatients],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", manage.PERMISSIONS, label="Clinician"),
        Role("nurse", "manage", [manage.RECEPTION, manage.TRIAGE], label="Nurse"),
        Role("receptionist", "manage", [manage.RECEPTION], label="Receptionist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.RECEPTION: _("Start visits and see the queue"),
                       manage.TRIAGE: _("Record vital signs and priority"),
                       manage.CLINICAL: _("See patients, write notes and diagnoses, discharge"),
                       member.MINE: _("See one's own visits")},
)
