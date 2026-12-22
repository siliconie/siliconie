"""Notifications' manifest: an inbox per person, live waiting, phone push, email and SMS, and people's choices."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, PLATFORM, Json, Manifest, PersonalData, Role, Settings, Template, Text

from . import __version__
from .application import events, personal
from .application.ports import Provider, Store
from .infrastructure.bridge import Providers, Receipts
from .infrastructure.log import LogProvider
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("notifications", [
    Json("routes", default={}, scope=CONTAINER,
         label='Which providers send each channel, in the order they are tried, such as {"sms": ["bong_sms"]}. '
               "A channel left out is sent by every provider serving it."),
    Text("calling_code", default="", scope=PLATFORM, max_length=4,
         label="The country calling code for phone numbers typed without one, such as 255: a broadcast to "
               "0712 345 678 then goes to +255712345678. Empty: such numbers are refused."),
])

manifest = Manifest(
    name="notifications",
    summary="An inbox for every person, kept live, and sent on through the push, email and SMS providers installed.",
    tier="supporting",
    categories=["communication.notifications", "communication.push"],
    tags=["inbox", "realtime", "webhooks"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=events.ALL,
    listeners=personal.LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, *platform.PERMISSIONS, *manage.INTERNAL, *platform.INTERNAL],
    settings=settings,
    contracts=[Store, Provider],
    plugins=[DjangoStore, LogProvider, Providers, Receipts],
    templates=[
        Template("notifications.message", subject="{{ title }}",
                 body="{{ title }}\n\n{% if body %}{{ body }}\n\n{% endif %}{% if link %}{{ link }}\n{% endif %}"),
    ],
    personal_data=[
        PersonalData("notifications.inbox", personal.export, personal.erase,
                     "The notifications sent to a person, their devices for phone push and their choices."),
    ],
    roles=[
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.OWN: _("Read your notifications and choose how they reach you"),
        manage.SEND: _("Send notifications to members here"),
        platform.SEND: _("Send notifications to anyone, or to every member of a place"),
        platform.PROVIDERS: _("See the providers that send notifications, and whether they are set up"),
        platform.TEST: _("Send a test message through a provider"),
    },
)
