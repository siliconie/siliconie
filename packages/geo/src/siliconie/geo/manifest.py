"""Geo's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="geo",
    summary="Places on the map: addresses checked one way, distances, areas a service covers, saved addresses.",
    tier="supporting",
    categories=["location.addresses", "location.maps"],
    tags=["distance", "areas", "address-book", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4"},
    commands=member.OPERATIONS,
    permissions=member.PERMISSIONS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in")],
    personal_data=[PersonalData("geo.addresses", personal.export, personal.erase,
                                description="Addresses the person saved")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={member.KEEP: _("Save addresses to use again")},
)
