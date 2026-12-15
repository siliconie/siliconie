"""Assets' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role, TypeSpec

from . import __version__
from .application.ports import Store
from .domain import entities as e
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="assets",
    summary="Things a place uses to work: vehicles, vessels, aircraft and machines, with capacity and state.",
    tier="supporting",
    categories=["sectors.transport"],
    tags=["vehicles", "fleet", "equipment"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4"},
    types=[
        TypeSpec(e.ASSET, abstract=True, summary="Something a place uses to do its work"),
        TypeSpec(e.VEHICLE, extends=e.ASSET, parent_version=1, summary="Moves on land: road, rail, two wheels"),
        TypeSpec(e.VESSEL, extends=e.ASSET, parent_version=1, summary="Moves on water"),
        TypeSpec(e.AIRCRAFT, extends=e.ASSET, parent_version=1, summary="Moves by air"),
        TypeSpec(e.MACHINE, extends=e.ASSET, parent_version=1, summary="Works in one place: a forklift, a generator"),
    ],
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
    permission_labels={manage.KEEP: _("Add and change the place's vehicles and equipment"),
                       manage.READ: _("See the place's vehicles and equipment")},
)
