"""Goals' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import People, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("goals", [
    Bool("self_set", default=True, scope=CONTAINER, permission=manage.WRITE,
         label="Members may draft their own goals to propose; otherwise only managers and HR set them"),
])

manifest = Manifest(
    name="goals",
    summary="Goals for people and places, nested across places, with measures, check-ins and rolled-up progress.",
    tier="supporting",
    categories=["people.hr"],
    tags=["okr", "objectives", "key-results", "targets", "kpi"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.goals.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.goals.infrastructure.employment", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, People],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("goals.mine", personal.export, personal.erase,
                                description="Goals and what was written checking in on them")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's goals"),
                       manage.WRITE: _("Set, agree and close goals"),
                       member.OWN: _("Keep your own goals, and agree your team's")},
)
