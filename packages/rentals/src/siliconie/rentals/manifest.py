"""Rentals' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("rentals", [
    Number("bill_days", default=7, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=28,
           label="Days before rent is due that it is billed"),
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.WRITE, label="Currency of new leases"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="rentals",
    summary="Letting property: units, leases and tenants, monthly rent and deposits billed through billing.",
    tier="supporting",
    categories=["sectors.hospitality", "commerce.billing"],
    tags=["rentals", "property", "landlords", "tenants", "leases", "rent", "deposits", "housing"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "billing": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.rentals.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    listeners=[*listening.LISTENERS],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("property_agent", "manage", [manage.READ, manage.LEASE], label="Property agent"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See properties, units, leases and rent"),
                       manage.WRITE: _("Set up properties and units"),
                       manage.LEASE: _("Let units, bill rent and end leases"),
                       member.TENANT: _("See one's own leases")},
)
