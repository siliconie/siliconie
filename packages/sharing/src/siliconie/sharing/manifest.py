"""Sharing's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Manifest, Number, PersonalData, Role, Settings, Text

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .domain import entities as e
from .infrastructure.store import DjangoStore
from .interface import manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("sharing", [
    Text("public_url", default="", scope=CONTAINER, max_length=300, permission=manage.MANAGE,
         label="The address of the page that opens private links, such as https://app.example.com/shared"),
    Number("most_days", default=e.MOST_DAYS, minimum=1, maximum=e.MOST_DAYS, scope=CONTAINER,
           permission=manage.MANAGE, label="How many days a private link may last at most"),
])

manifest = Manifest(
    name="sharing",
    summary="Private links that let whoever holds one see one thing, such as a document, until an end date.",
    tier="supporting",
    categories=["content.documents"],
    tags=["sharing", "private-links", "access"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, public.OPEN],
    events=EVENTS,
    settings=settings,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("sharing.shares", personal.export, personal.forget,
                                description="Private links the person made or took back")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={member.USE: _("Make private links to things they may share"),
                       manage.MANAGE: _("See and take back every private link into the place"),
                       public.OPEN: _("Open a private link")},
)
