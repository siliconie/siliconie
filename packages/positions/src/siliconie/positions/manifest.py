"""Positions' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Holders, Store
from .domain.entities import POSITION
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="positions",
    summary="Jobs and the positions people hold: reporting lines, headcount, the roles a position grants, successors.",
    tier="supporting",
    categories=["people.hr"],
    tags=["org-chart", "jobs", "reporting-lines", "succession", "headcount"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("skills", "siliconie.positions.infrastructure.skills", ">=0.1,<0.2",
                              implements={POSITION: ["skills.target"]})],
    types=[TypeSpec(POSITION, summary="A seat in an organisation for a job")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Holders],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("positions.successors", personal.export, personal.erase,
                                description="Positions the person is named as a possible successor for")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's jobs and positions"),
                       manage.WRITE: _("Set up jobs and positions"),
                       manage.SUCCESSION: _("See and name successors"),
                       member.SEE: _("See the organisation chart")},
)
