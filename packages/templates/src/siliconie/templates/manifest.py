"""Templates' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Kind, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="templates",
    summary="Templates to share and make things from (a website, a form, a project), for any package that plugs in "
            "a kind.",
    tier="supporting",
    categories=["content.publishing"],
    tags=["templates", "gallery", "starters", "sharing"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *platform.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *platform.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Kind],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("moderator", "platform", platform.PERMISSIONS, label="Moderator"),
    ],
    personal_data=[PersonalData("templates.authored", personal.export, personal.erase,
                                description="Templates the person started")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's templates"),
                       manage.WRITE: _("Write, publish and withdraw the place's templates"),
                       manage.USE: _("Make things from templates"),
                       member.BROWSE: _("Browse the template gallery"),
                       platform.MODERATE: _("Hide templates any place shares with everyone")},
)
