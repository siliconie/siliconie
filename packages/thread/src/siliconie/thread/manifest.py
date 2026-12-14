"""Thread's manifest: conversations, direct, in groups or about a subject another package owns; numbered
messages with attachments, stickers and replies; read marks, typing and waiting for what changes."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Store, Subject
from .infrastructure import builds, engaging, notices
from .infrastructure.builds import BuildRequests
from .infrastructure.engaging import Messages, Threads
from .infrastructure.store import DjangoStore
from .interface import member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("thread", [
    Number("max_people", default=256, minimum=2, maximum=5000, scope=CONTAINER,
           permission="kernel.settings.change", label="The most people a group may have"),
])

manifest = Manifest(
    name="thread",
    summary="Conversations: direct, groups and about anything, with attachments, stickers, replies and read marks.",
    tier="supporting",
    categories=["communication.chat"],
    tags=["conversations", "messages", "groups", "attachments", "voice", "read-receipts"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "authority": ">=0.1.2,<0.2", "storage": ">=0.1.1,<0.2", "notifications": ">=0.1,<0.2",
              "engagement": ">=0.1.6,<0.2"},
    types=[TypeSpec("thread.thread", summary="A conversation"), TypeSpec("thread.message", summary="A message in one")],
    implements={"thread.thread": ["engagement.target"], "thread.message": ["engagement.target"],
                "container.build": ["thread.subject"]},
    commands=member.OPERATIONS,
    events=EVENTS,
    listeners=[*engaging.LISTENERS, *notices.LISTENERS, *builds.LISTENERS],
    permissions=member.PERMISSIONS,
    settings=settings,
    contracts=[Store, Subject],
    plugins=[DjangoStore, Messages, Threads, BuildRequests],
    # Where form is installed, people talk with whoever answered a form about the answer.
    integrations=[Integration("form", "siliconie.thread.infrastructure.answers", ">=0.1.7,<0.2",
                              implements={"form.response": ["thread.subject"]})],
    roles=[Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in")],
    personal_data=[PersonalData("thread.messages", personal.export, personal.erase,
                                description="Messages sent and conversations taken part in")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={member.USE: _("Talk with others in conversations")},
)
