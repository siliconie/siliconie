"""Labs' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Health, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="labs",
    summary="Lab tests ordered at a visit: samples, results flagged against ranges, checked by a second person and "
            "released.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["laboratory", "lab-tests", "results", "samples", "clinics", "hospitals"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.1,<0.2", "visits": ">=0.1.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.labs.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Health],
    plugins=[DjangoStore, FromHealth],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clinician", "manage", [manage.ORDER], label="Clinician"),
        Role("lab_technician", "manage", [manage.ORDER, manage.LAB], label="Lab technician"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.ORDER: _("Order lab tests and read results"),
                       manage.LAB: _("Take samples, enter and release results"),
                       manage.CATALOGUE: _("Keep the lab's test catalogue"),
                       member.MINE: _("See one's own lab results")},
)
