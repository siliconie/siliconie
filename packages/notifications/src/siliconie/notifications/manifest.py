"""Notifications' manifest: an inbox per person, live waiting, phone push, email and SMS, and people's choices."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import PLATFORM, Manifest, PersonalData, Role, SecretRef, Settings, Template

from . import __version__
from .application import events, personal
from .application.ports import Push, Store
from .infrastructure.push import FirebasePush, LogPush
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("notifications", [
    SecretRef("push.firebase", default="secret://notifications/firebase", scope=PLATFORM,
              label="Firebase service account (its JSON file) for phone push"),
])

manifest = Manifest(
    name="notifications",
    summary="An inbox for every person, kept live, and sent on by phone push, email or SMS as they choose.",
    tier="supporting",
    categories=["communication.notifications", "communication.push"],
    tags=["inbox", "firebase", "fcm", "realtime"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=events.ALL,
    listeners=personal.LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, *platform.PERMISSIONS, *manage.INTERNAL],
    settings=settings,
    contracts=[Store, Push],
    plugins=[DjangoStore, FirebasePush, LogPush],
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
    },
)
