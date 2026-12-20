"""Merging's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import LISTENERS, DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="merging",
    summary="Bring one branch of a repository into another, whole or in part, and settle what both changed.",
    tier="supporting",
    categories=["content.documents"],
    tags=["version-control", "merge", "conflicts", "branches"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "versions": ">=0.1.1,<0.2"},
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
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.PREVIEW: _("See what merging two branches would do"),
                       manage.MERGE: _("Merge branches")},
)
