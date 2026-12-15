"""Pricing's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="pricing",
    summary="Rate cards: what a service costs by area, weight, distance and value, with surcharges.",
    tier="supporting",
    categories=["commerce.billing"],
    tags=["rate-cards", "surcharges", "quotes"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "geo": ">=0.1.0,<0.2"},
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.KEEP: _("Set the place's prices"), manage.READ: _("See the place's prices")},
)
