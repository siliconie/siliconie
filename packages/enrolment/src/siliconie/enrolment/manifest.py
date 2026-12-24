"""Enrolment's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.holds import Holds
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="enrolment",
    summary="Students and their guardians, what they are enrolled in, and the classes they sit in, year by year.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["student", "guardian", "parent", "enrolment", "class", "promotion", "graduation", "school", "college"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "academics": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.enrolment.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("admissions", "siliconie.enrolment.infrastructure.admitting", ">=0.1,<0.2")],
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
    personal_data=[PersonalData("enrolment.students", personal.export, personal.erase,
                                description="Student records about someone, and where they are a guardian")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See students, their guardians and classes"),
                       manage.WRITE: _("Add students, enrol them, sit them in classes and move them on"),
                       member.OWN: _("See yourself as a student, and the students you are a guardian of")},
)
