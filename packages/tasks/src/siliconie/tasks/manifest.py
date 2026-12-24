"""Tasks' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Scope, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="tasks",
    summary="Tasks about anything: assignees, due dates, subtasks, checklists, dependencies, a board and time logged.",
    tier="supporting",
    categories=["work.tasks"],
    tags=["todo", "kanban", "checklists", "timesheets"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.tasks.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Scope],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("tasks.mine", personal.export, personal.erase,
                                description="Tasks given to someone and the time they logged")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See every task in the place"),
                       manage.WRITE: _("Add, change and remove any task, and log time for anyone"),
                       member.WORK: _("Work on tasks given to you")},
)
