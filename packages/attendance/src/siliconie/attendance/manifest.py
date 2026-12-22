"""Attendance's manifest: the root wiring that brings its four layers together."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Integration, Json, Manifest, Number, PersonalData, Role, Settings, Text

from . import __version__
from .application import days, personal
from .application.events import EVENTS
from .application.ports import Away, People, Schedule, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("attendance", [
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()),
           scope=CONTAINER, permission=manage.CONFIGURE, label="The place's time zone: which day a check-in is on"),
    Text("day_starts", default=days.DAY_STARTS, max_length=5, scope=CONTAINER, permission=manage.CONFIGURE,
         label="When work starts, HH:MM, for anyone without a shift"),
    Number("grace_minutes", default=days.GRACE, minimum=0, maximum=240, scope=CONTAINER,
           permission=manage.CONFIGURE, label="Minutes after the start that still count as on time"),
    Number("day_minutes", default=days.DAY_MINUTES, minimum=60, maximum=1440, scope=CONTAINER,
           permission=manage.CONFIGURE, label="Minutes in a normal day's work, beyond which overtime may be asked"),
    Json("working_days", default=days.WORKING, scope=CONTAINER, permission=manage.CONFIGURE,
         label="The days of the week people work, from 0 (Monday) to 6 (Sunday): other days are not absent"),
])

manifest = Manifest(
    name="attendance",
    summary="Checking in and out, lateness against shifts, overtime, and timesheets a manager approves.",
    tier="supporting",
    categories=["people.attendance", "people.hr"],
    tags=["time-tracking", "clock-in", "timesheets", "overtime"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.attendance.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.attendance.infrastructure.employment", ">=0.1,<0.2"),
        Integration("roster", "siliconie.attendance.infrastructure.roster", ">=0.1.1,<0.2"),
        Integration("leave", "siliconie.attendance.infrastructure.leave", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, People, Schedule, Away],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("attendance.days", personal.export, personal.erase,
                                description="Days at work with check-in places, overtime and timesheets")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's attendance"),
                       manage.WRITE: _("Keep days and decide overtime and timesheets"),
                       manage.CONFIGURE: _("Set working hours and send approved timesheets back"),
                       member.OWN: _("Check in and out, and decide your team's overtime and timesheets")},
)
