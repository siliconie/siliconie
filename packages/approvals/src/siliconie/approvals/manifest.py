"""Approvals' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="approvals",
    summary="Who approves what, in which order: steps by role, person and amount. Nobody approves their own work.",
    tier="supporting",
    categories=["compliance.audit"],
    tags=["approvals", "sign-off", "separation-of-duties", "workflow"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "authority": ">=0.1.2,<0.2", "notifications": ">=0.1,<0.2"},
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    listeners=notices.LISTENERS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.DECIDE], label="Manager"),
    ],
    personal_data=[PersonalData("approvals.requests", personal.export, personal.erase,
                                description="What the person asked to have approved, and what they decided")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See every approval request in the place"),
                       manage.DECIDE: _("Decide approval requests they are named for"),
                       manage.CONFIGURE: _("Set who approves what")},
)
