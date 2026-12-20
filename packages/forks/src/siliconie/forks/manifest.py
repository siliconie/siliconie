"""Forks' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import LISTENERS, DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="forks",
    summary="Copy a repository with its origin and licence, take updates from it and send changes back.",
    tier="supporting",
    categories=["content.documents"],
    tags=["version-control", "copies", "licences", "reuse"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4", "versions": ">=0.1.2,<0.2", "merging": ">=0.1.1,<0.2",
              "proposals": ">=0.1.1,<0.2"},
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    listeners=LISTENERS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("forks.copies", personal.export, personal.forget,
                                description="Copies the person made, and changes they sent back")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See copies, where they came from and what was sent back"),
                       manage.COPY: _("Copy repositories here, update the copies and send changes back"),
                       manage.OFFER: _("Say who may copy the place's repositories, and on what terms")},
)
