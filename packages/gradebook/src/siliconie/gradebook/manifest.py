"""Gradebook's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.holds import Holds
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="gradebook",
    summary="Assessments a class sits, the marks students get, grading scales, results and report cards.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["gradebook", "marks", "exam", "test", "grade", "report-card", "ranking", "school"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "academics": ">=0.1,<0.2", "enrolment": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.gradebook.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore, Holds],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("registrar", "manage", manage.PERMISSIONS, label="Registrar"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See assessments, marks and results"),
                       manage.WRITE: _("Set grading scales, and any class's assessments and marks"),
                       member.OWN: _("Mark your subjects, and see your or your child's report card")},
)
