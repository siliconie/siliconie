"""Engagement's manifest: reactions, ratings, bookmarks, follows, shares, mentions and reports on anything another
package plugs in as a target, counts kept per target, moderation, and sticker packs."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import MODERATE, Store, TargetType
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="engagement",
    summary="Reactions, ratings, bookmarks, follows, shares, mentions and reports on anything, with stickers.",
    tier="supporting",
    categories=["communication.chat", "content.publishing"],
    tags=["reactions", "ratings", "reviews", "bookmarks", "follows", "mentions", "moderation", "stickers"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "storage": ">=0.1.1,<0.2", "notifications": ">=0.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=EVENTS,
    listeners=notices.LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, *platform.PERMISSIONS],
    contracts=[Store, TargetType],
    plugins=[DjangoStore],
    roles=[
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("moderator", "platform", [MODERATE], label="Moderator"),
        Role("sticker_curator", "platform", manage.PERMISSIONS, label="Sticker curator"),
    ],
    personal_data=[
        PersonalData("engagement.activity", personal.export, personal.erase,
                     description="Reactions, ratings, bookmarks, follows, shares, mentions and reports"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.USE: _("React to, rate, bookmark, follow, share and report what you may see"),
        manage.STICKERS: _("Make and change sticker packs"),
        MODERATE: _("Decide reports on anything across the platform"),
    },
)
