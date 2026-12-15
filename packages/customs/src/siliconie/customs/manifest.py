"""Customs' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="customs",
    summary="Customs declarations: HS-coded lines, duties from the place's tariff, assessed, paid and cleared.",
    tier="domain",
    categories=["sectors.transport"],
    tags=["declarations", "duties", "clearance"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "settlement": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("clearing_agent", "manage", manage.PERMISSIONS, label="Clearing agent"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.CLEAR: _("Make customs declarations and keep the tariff"),
                       manage.READ: _("See customs declarations made for the place")},
)
