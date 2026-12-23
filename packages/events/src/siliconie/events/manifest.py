"""Events' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import doors, personal
from .application.events import EVENTS
from .application.ports import Checkout, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="events",
    summary="Events with ticket types, free or paid sign-up, a pass per seat, reminders and who came.",
    tier="supporting",
    categories=["work.scheduling"],
    tags=["events", "tickets", "rsvp", "conferences"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "passes": ">=0.1,<0.2"},
    integrations=[
        Integration("payments", "siliconie.events.infrastructure.paying", ">=0.1.17,<0.2"),
        Integration("notifications", "siliconie.events.infrastructure.notices", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    listeners=doors.LISTENERS,
    contracts=[Store, Checkout],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("events.mine", personal.export, personal.erase,
                                description="Events someone registered for and what they paid")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's events and who registered"),
                       manage.WRITE: _("Plan events, their tickets and registrations"),
                       member.ATTEND: _("Register for events")},
)
