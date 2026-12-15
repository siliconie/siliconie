"""Freight's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role, TypeSpec

from . import __version__
from .application.events import EVENTS
from .application.ports import BOOKING, Store
from .infrastructure import claiming
from .infrastructure.claiming import BookingClaims
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="freight",
    summary="Sea and air freight: bookings on scheduled departures, confirmed with a bill, tracked and charged.",
    tier="domain",
    categories=["sectors.transport"],
    tags=["sea-freight", "air-freight", "bookings"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "geo": ">=0.1.0,<0.2", "schedules": ">=0.1,<0.2",
              "settlement": ">=0.1,<0.2", "claims": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.LOOK],
    events=EVENTS,
    listeners=[*claiming.LISTENERS],
    types=[TypeSpec(BOOKING, summary="Space booked on a sea or air freight departure")],
    implements={BOOKING: ["claims.subject"]},
    contracts=[Store],
    plugins=[DjangoStore, BookingClaims],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("freight_clerk", "manage", manage.PERMISSIONS, label="Freight clerk"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.BOOK: _("Book freight for the place"),
                       manage.OPERATE: _("Answer and move freight bookings on the place's departures"),
                       public.LOOK: _("Track freight by its bill number")},
)
