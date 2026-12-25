"""Lots' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="lots",
    summary="Batches with a sealed history, split, combined and processed, recalled with all made from them, traced back.",
    tier="supporting",
    categories=["sectors.agriculture"],
    tags=["lots", "batches", "traceability", "recalls", "harvests", "minerals", "supply-chain"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.VIEW],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("lot_keeper", "manage", [manage.READ, manage.WRITE], label="Keeps lots"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See lots and their history"),
                       manage.WRITE: _("Make lots and record what happens to them"),
                       manage.RECALL: _("Recall lots"),
                       public.VIEW: _("Trace a public lot")},
)
