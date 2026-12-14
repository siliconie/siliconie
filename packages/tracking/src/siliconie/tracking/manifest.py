"""Tracking's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Duration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Store, Subject
from .infrastructure.store import DjangoStore
from .interface import member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("tracking", [
    Duration("position.keep", default="30d", minimum="1h", maximum="3650d",
             label="How long positions are kept after they are reported"),
])

manifest = Manifest(
    name="tracking",
    summary="Where things are: milestones and live positions for anything a package declares trackable.",
    tier="supporting",
    categories=["location.maps"],
    tags=["milestones", "live-location", "delivery"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "geo": ">=0.1,<0.2"},
    commands=member.OPERATIONS,
    events=EVENTS,
    permissions=member.PERMISSIONS,
    settings=settings,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in")],
    personal_data=[PersonalData("tracking.positions", personal.export, personal.erase,
                                description="Positions the person reported while carrying something")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.FOLLOW: _("Follow what you may: its steps and where it is"),
        member.REPORT: _("Say where something you carry is"),
    },
)
