"""Bookings' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Checkout, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("bookings", [
    Number("step_minutes", default=30, scope=CONTAINER, permission=manage.WRITE, minimum=5, maximum=240,
           label="Minutes between the start times offered"),
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.WRITE,
         label="Currency of new services' prices"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone of new resources' opening hours"),
])

manifest = Manifest(
    name="bookings",
    summary="Appointments and reservations: services, resources and their hours, open slots, deposits, reminders.",
    tier="supporting",
    categories=["work.scheduling", "sectors.hospitality", "sectors.health"],
    tags=["bookings", "appointments", "reservations", "slots", "calendar", "deposits", "tourism", "salons"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("payments", "siliconie.bookings.infrastructure.paying", ">=0.1.17,<0.2"),
                  Integration("notifications", "siliconie.bookings.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Checkout],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("front_desk", "manage", [manage.READ, manage.DIARY], label="Front desk"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See services, resources and bookings"),
                       manage.WRITE: _("Set up services, resources and their hours"),
                       manage.DIARY: _("Book, approve, move and cancel bookings"),
                       member.BOOK: _("Book")},
)
