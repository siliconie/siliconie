"""Academics' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Uses
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("academics", [
    Bool("keep_to_curriculum", default=True, scope=CONTAINER, permission=manage.WRITE,
         label="A class only takes subjects its stage's curriculum lists"),
])

manifest = Manifest(
    name="academics",
    summary="A school's or college's years and terms, programmes, subjects and curriculum, classes, and who "
            "teaches what.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["school", "college", "academic-year", "term", "curriculum", "class", "stream", "subject", "teacher"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.academics.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, Uses],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("registrar", "manage", manage.PERMISSIONS, label="Registrar"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("academics.teaching", personal.export, personal.erase,
                                description="The classes someone leads and the subjects they teach")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the years, programmes, subjects and classes"),
                       manage.WRITE: _("Set up years, programmes, subjects and classes, and who teaches what"),
                       member.OWN: _("See the classes you lead and teach")},
)
