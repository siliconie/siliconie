"""Hiring's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Hirer, Positions, Scorecards, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="hiring",
    summary="Job openings, a public jobs page, candidates and applications through stages, interviews and offers.",
    tier="supporting",
    categories=["people.recruitment"],
    tags=["applicant-tracking", "jobs", "job-board", "interviews", "offers"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.hiring.infrastructure.notices", ">=0.1,<0.2"),
        Integration("scoring", "siliconie.hiring.infrastructure.scoring", ">=0.1,<0.2"),
        Integration("positions", "siliconie.hiring.infrastructure.positions", ">=0.1,<0.2"),
        Integration("employment", "siliconie.hiring.infrastructure.employment", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.LOOK],
    events=EVENTS,
    contracts=[Store, Scorecards, Positions, Hirer],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("hiring.applications", personal.export, personal.erase,
                                description="Applications a person made, their answers, interviews and offers")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See openings, candidates and applications"),
                       manage.WRITE: _("Run openings, move applications and book interviews"),
                       manage.OFFERS: _("Make offers and hire"),
                       member.INTERVIEW: _("Hold interviews you are named for and give your verdict"),
                       public.LOOK: _("Read jobs, apply, and follow your applications")},
)
