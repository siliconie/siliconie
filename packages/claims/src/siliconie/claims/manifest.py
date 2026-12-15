"""Claims' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .infrastructure.store import DjangoStore
from .interface import filing, manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="claims",
    summary="Claims for lost, damaged or late goods: filed with evidence, decided, and settled.",
    tier="supporting",
    categories=["customers.support"],
    tags=["lost-goods", "damage", "evidence"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "storage": ">=0.1.2,<0.2"},
    commands=[*manage.OPERATIONS, *filing.OPERATIONS],
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", [manage.FILE], label="Everyone signed in"),
    ],
    personal_data=[PersonalData("claims.claims", personal.export, personal.erase,
                                description="Claims the person filed for themself")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See claims against the place"), manage.DECIDE: _("Decide claims"),
                       manage.FILE: _("File claims")},
)
