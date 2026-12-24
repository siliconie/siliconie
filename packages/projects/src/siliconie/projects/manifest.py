"""Projects' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .infrastructure.tasks import ProjectTasks
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="projects",
    summary="Projects with a team, milestones, a risk and issue register, a budget and costs, on top of tasks.",
    tier="supporting",
    categories=["work.tasks"],
    tags=["projects", "milestones", "risks", "budget"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "tasks": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.projects.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore, ProjectTasks],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("projects.mine", personal.export, personal.erase,
                                description="The project teams someone is on and the risks they own")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See every project here"),
                       manage.WRITE: _("Run any project here"),
                       member.TEAM: _("Work on the projects you are on")},
)
