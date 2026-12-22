"""Employment's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, PersonalData, Role, Settings, Text, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .domain.entities import EMPLOYEE
from .infrastructure import holders
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("employment", [
    Text("number_prefix", default="EMP-", scope=CONTAINER, max_length=10, permission=manage.CONFIGURE,
         label="What new staff numbers start with, before a running number such as 0001"),
    Number("contract_notice_days", default=30, minimum=0, maximum=365, scope=CONTAINER, permission=manage.CONFIGURE,
           label="Days before a contract ends that the employee's manager is told (0: not told)"),
])

manifest = Manifest(
    name="employment",
    summary="Staff records and who holds which position: hiring, moves, contracts, history and warnings.",
    tier="supporting",
    categories=["people.hr"],
    tags=["staff", "employees", "contracts", "onboarding", "offboarding"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "authority": ">=0.1.6,<0.2", "positions": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.employment.infrastructure.notices", ">=0.1,<0.2")],
    types=[TypeSpec(EMPLOYEE, summary="A person's staff record in a place")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    settings=settings,
    events=EVENTS,
    listeners=holders.LISTENERS,
    contracts=[Store],
    plugins=[DjangoStore, *holders.PLUGINS],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("employment.records", personal.export, personal.erase,
                                description="Staff records, employments, contracts and warnings")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's staff"),
                       manage.WRITE: _("Hire, move and end staff, and keep their contracts"),
                       manage.PRIVATE: _("See and change staff's private details and warnings"),
                       manage.CONFIGURE: _("Set how staff numbers and contract notices work"),
                       member.OWN: _("See your own staff record")},
)
