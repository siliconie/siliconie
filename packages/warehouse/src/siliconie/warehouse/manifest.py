"""Warehouse's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.ports import Store
from .infrastructure import listening
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="warehouse",
    summary="Storage for others: locations, goods received for clients, moves, counts and release orders.",
    tier="domain",
    categories=["sectors.transport"],
    tags=["storage-3pl", "stock-locations", "releases"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "geo": ">=0.1.0,<0.2", "settlement": ">=0.1,<0.2",
              "customs": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    listeners=[*listening.LISTENERS],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("storekeeper", "manage", [manage.OPERATE], label="Storekeeper"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.OPERATE: _("Run the place's warehouse"),
                       manage.STORE: _("See the place's goods in warehouses and ask for them to go out")},
)
