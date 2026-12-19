"""Credentials' manifest: the root wiring that brings its four layers together."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("credentials", [
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.CONFIGURE, label="The place's time zone: what day it is for expiry and reminders"),
])

manifest = Manifest(
    name="credentials",
    summary="Licences and certificates of places and people: what is held until when, who checked it, and reminders.",
    tier="supporting",
    categories=["compliance.legal"],
    tags=["licences", "certificates", "expiry", "verification"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "storage": ">=0.1.2,<0.2", "notifications": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    settings=settings,
    events=EVENTS,
    listeners=notices.LISTENERS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE, manage.CHECK], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("credentials.records", personal.export, personal.erase,
                                description="Licences and certificates about the person, and the checks they made")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's and its members' credentials"),
                       manage.WRITE: _("Keep and share credentials"),
                       manage.CHECK: _("Check credentials others share"),
                       manage.CONFIGURE: _("Set the kinds of credentials"),
                       member.MINE: _("Keep their own credentials")},
)
