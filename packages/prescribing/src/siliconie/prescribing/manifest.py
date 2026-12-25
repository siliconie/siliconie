"""Prescribing's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Health, Stock, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="prescribing",
    summary="Prescriptions written at a visit, checked against the patient's allergies, handed out at the "
            "pharmacy from stock.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["prescriptions", "pharmacy", "medicines", "dispensing", "allergies", "clinics"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.1,<0.2", "visits": ">=0.1.1,<0.2"},
    integrations=[Integration("inventory", "siliconie.prescribing.infrastructure.stocking", ">=0.1.9,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Health, Stock],
    plugins=[DjangoStore, FromHealth],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", [manage.PRESCRIBE], label="Clinician"),
        Role("pharmacist", "manage", [manage.DISPENSE], label="Pharmacist"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.PRESCRIBE: _("Write and cancel prescriptions"),
                       manage.DISPENSE: _("Hand out prescriptions"),
                       member.MINE: _("See one's own prescriptions")},
)
