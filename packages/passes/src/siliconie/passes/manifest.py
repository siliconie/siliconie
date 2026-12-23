"""Passes' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="passes",
    summary="Passes that let someone in: a code or QR, checked at the door, for events, sessions, gyms or anything.",
    tier="supporting",
    categories=["work.scheduling"],
    tags=["tickets", "check-in", "qr", "access"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("door", "manage", [manage.CHECK], label="Door staff"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("passes.mine", personal.export, personal.erase,
                                description="Passes someone holds and when they were used")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's passes and the door log"),
                       manage.WRITE: _("Issue and revoke passes"),
                       manage.CHECK: _("Check passes at the door"),
                       member.OWN: _("See your own passes")},
)
