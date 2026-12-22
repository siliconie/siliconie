"""Leave's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Json, Manifest, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Approver, Flow, Store
from .application.requests import WORKING
from .domain.entities import REQUEST
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("leave", [
    Json("working_days", default=WORKING, scope=CONTAINER, permission=manage.CONFIGURE,
         label="The days of the week people work, from 0 (Monday) to 6 (Sunday): only these count as leave"),
])

manifest = Manifest(
    name="leave",
    summary="Kinds of leave, yearly balances with carry-over, holidays, and requests a manager or flow approves.",
    tier="supporting",
    categories=["people.hr", "people.attendance"],
    tags=["time-off", "absence", "holidays", "vacation", "pto"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.leave.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.leave.infrastructure.employment", ">=0.1,<0.2"),
        Integration("approvals", "siliconie.leave.infrastructure.approving", ">=0.1,<0.2",
                    implements={REQUEST: ["approvals.subject"]}),
    ],
    types=[TypeSpec(REQUEST, summary="A request for days off")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, Approver, Flow],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("leave.taken", personal.export, personal.erase,
                                description="Leave balances and requests, with their reasons")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's leave"),
                       manage.WRITE: _("Decide leave and keep balances"),
                       manage.CONFIGURE: _("Set up kinds of leave and holidays"),
                       member.OWN: _("Ask for your own leave, and decide your team's")},
)
