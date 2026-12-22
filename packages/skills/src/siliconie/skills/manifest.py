"""Skills' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.ports import Store, Target
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="skills",
    summary="A catalogue of skills, who holds which and how well, what a position or project needs, and the gaps.",
    tier="supporting",
    categories=["people.hr", "people.recruitment"],
    tags=["competencies", "skills-matrix", "gap-analysis", "talent"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    contracts=[Store, Target],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("skills.held", personal.export, personal.erase,
                                description="The skills the person holds, their levels and evidence")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See who holds which skills, and what targets need"),
                       manage.WRITE: _("Confirm members' skills"),
                       manage.CONFIGURE: _("Keep the skills catalogue and what targets need"),
                       member.OWN: _("Keep your own skills")},
)
