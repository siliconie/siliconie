"""Registers' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, Number, Role, Settings

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.holds import Holds
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("registers", [
    Number("days_to_correct", default=7, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=60,
           label="Days a teacher may still take or correct a register"),
    Bool("tell_guardians", default=True, scope=CONTAINER, permission=manage.WRITE,
         label="Tell guardians with accounts when their child is marked absent"),
])

manifest = Manifest(
    name="registers",
    summary="A class's register, day by day or lesson by lesson, and how each student attends.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["register", "roll-call", "attendance", "absence", "lateness", "school", "class"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "academics": ">=0.1,<0.2", "enrolment": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.registers.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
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
    permission_labels={manage.READ: _("See registers and how students attend"),
                       manage.WRITE: _("Take or correct any register, and excuse absences"),
                       member.OWN: _("Take your classes' registers, and see how you or your child attend")},
)
