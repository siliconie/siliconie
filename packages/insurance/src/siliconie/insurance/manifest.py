"""Insurance's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Billing, Health, Store
from .infrastructure.store import DjangoStore, FromHealth
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("insurance", [
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.SETUP,
         label="Time zone the day of a visit is counted in"),
])

manifest = Manifest(
    name="insurance",
    summary="Health insurance: the schemes a place takes, patients' cover, and claims to schemes for visits.",
    tier="supporting",
    categories=["sectors.health"],
    tags=["insurance", "claims", "nhif", "medical-schemes", "cover", "clinics", "hospitals"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "patients": ">=0.1.1,<0.2", "visits": ">=0.1.1,<0.2"},
    settings=settings,
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    integrations=[Integration("billing", "siliconie.insurance.infrastructure.invoicing", ">=0.1.8,<0.2")],
    contracts=[Store, Health, Billing],
    plugins=[DjangoStore, FromHealth],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("claims_clerk", "manage", [manage.READ, manage.COVER, manage.CLAIM], label="Claims clerk"),
        Role("receptionist", "manage", [manage.READ, manage.COVER], label="Receptionist"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See schemes, cover and claims"),
                       manage.COVER: _("Add and end patients' cover"),
                       manage.CLAIM: _("Draft, submit and record claims"),
                       manage.SETUP: _("Set up the schemes this place takes")},
)
