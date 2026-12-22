"""Activities' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .infrastructure.store import DjangoStore
from .interface import jobs, manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="activities",
    summary="Calls, meetings, visits, tasks and notes about anything a place keeps, with due times and reminders.",
    tier="supporting",
    categories=["customers.crm", "work.tasks"],
    tags=["activities", "follow-ups", "reminders", "calls", "meetings"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.activities.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("activities.taken_part", personal.export, personal.erase,
                                description="Activities the person made, looks after or takes part in")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's activities"),
                       manage.WRITE: _("Plan and record activities")},
)
