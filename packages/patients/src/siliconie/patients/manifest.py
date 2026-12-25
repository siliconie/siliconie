"""Patients' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="patients",
    summary="A health place's patients and their records, seen only by clinical staff and the patient, every look "
            "logged.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["patients", "medical-records", "clinics", "hospitals", "allergies", "privacy"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.patients.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", [manage.REGISTER, manage.CLINICAL], label="Clinician"),
        Role("receptionist", "manage", [manage.REGISTER], label="Receptionist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("patients.records", personal.export, personal.erase,
                                description="A person's health records at a place and who looked at them; erasing "
                                            "unlinks the account, as the place must keep the records")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.REGISTER: _("Register and find patients"),
                       manage.CLINICAL: _("Open and change patients' clinical records"),
                       manage.ADMIN: _("See who looked at records, archive records"),
                       member.MINE: _("See one's own health records")},
)
