"""Training's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Certificates, People, Skills, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="training",
    summary="Courses and sessions, enrolments and requests, and completion with certificates and skills.",
    tier="supporting",
    categories=["people.hr"],
    tags=["courses", "learning", "certification", "onboarding", "compliance-training"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.training.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.training.infrastructure.employment", ">=0.1,<0.2"),
        Integration("credentials", "siliconie.training.infrastructure.credentials", ">=0.1.2,<0.2"),
        Integration("skills", "siliconie.training.infrastructure.skills", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, People, Certificates, Skills],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("training.enrolments", personal.export, personal.erase,
                                description="Courses a person was enrolled in, how they did, and what they said")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See courses, sessions and enrolments"),
                       manage.WRITE: _("Run courses, enrol people and record how they did"),
                       member.OWN: _("Join courses, follow your training and decide your team's requests")},
)
