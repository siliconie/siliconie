"""Fx's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, platform
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="fx",
    summary="Exchange rates from a date on, for the platform and for each place, and conversion with them.",
    tier="supporting",
    categories=["finance.accounting"],
    tags=["exchange-rates", "currency", "conversion"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *platform.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *platform.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("super_admin", "platform", platform.PERMISSIONS, label="Super administrator"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See exchange rates and convert"), manage.WRITE: _("Set the place's rates"),
                       platform.READ: _("See the platform's exchange rates"),
                       platform.WRITE: _("Set the platform's exchange rates")},
)
