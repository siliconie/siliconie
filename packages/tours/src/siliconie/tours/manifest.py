"""Tours' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("tours", [
    Text("currency", default="USD", scope=CONTAINER, permission=manage.WRITE, label="The currency tours are priced in"),
    Number("reminder_days", default=3, scope=CONTAINER, permission=manage.WRITE, minimum=1, maximum=30,
           label="Days before setting off travellers are reminded"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone days are counted in"),
])

manifest = Manifest(
    name="tours",
    summary="Tours with an itinerary, departures with seats, and bookings with a deposit and balance through billing.",
    tier="supporting",
    categories=["sectors.hospitality", "commerce.billing"],
    tags=["tours", "safaris", "travel", "departures", "itineraries", "deposits"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "billing": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.tours.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.VIEW, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    listeners=[*listening.LISTENERS],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("tour_desk", "manage", [manage.READ, manage.DESK], label="Tour desk"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See tours, departures and bookings"),
                       manage.WRITE: _("Set up tours and departures, and call departures off"),
                       manage.DESK: _("Answer, cancel and close bookings"),
                       member.BOOK: _("Book tours"),
                       public.VIEW: _("Read a place's tours")},
)
