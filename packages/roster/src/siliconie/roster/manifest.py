"""Roster's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="roster",
    summary="Who works where and when: a place's crew, their skills, and their shifts.",
    tier="supporting",
    categories=["people.attendance", "work.scheduling"],
    tags=["crews", "shifts", "skills"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "actor": ">=0.1.3,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("roster.crews", personal.export, personal.erase,
                                description="Where the person is on a crew, and their shifts")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.KEEP: _("Choose the place's crew and give them shifts"),
                       manage.READ: _("See the place's crew and shifts"),
                       member.MINE: _("See your own shifts")},
)
