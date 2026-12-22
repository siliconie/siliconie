"""Appraisals' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Goals, People, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="appraisals",
    summary="Review cycles with self, manager and peer reviews, feedback any time, and improvement plans.",
    tier="supporting",
    categories=["people.hr"],
    tags=["performance-review", "360", "feedback", "pip", "evaluation"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.appraisals.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.appraisals.infrastructure.employment", ">=0.1,<0.2"),
        Integration("goals", "siliconie.appraisals.infrastructure.goals", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, People, Goals],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("appraisals.reviews", personal.export, personal.erase,
                                description="Reviews by and about the person, feedback and improvement plans")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's review cycles and reviews"),
                       manage.WRITE: _("Run review cycles and write reviews"),
                       manage.PRIVATE: _("See feedback and run improvement plans"),
                       member.OWN: _("Write and read your reviews, give feedback, and run your team's plans")},
)
