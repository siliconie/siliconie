"""Games' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("games", [
    Number("xp_per_correct", default=2, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=100,
           label="XP for each right answer in a game, where achievements is installed"),
])

manifest = Manifest(
    name="games",
    summary="Quick games from the question bank: timed questions, lives, points with a speed bonus, best scores.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["games", "trivia", "quiz-game", "scores", "leaderboard", "learning", "school"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "questions": ">=0.1,<0.2"},
    integrations=[Integration("achievements", "siliconie.games.infrastructure.rewarding", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("author", "manage", manage.PERMISSIONS, label="Game maker"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See games and the runs played"),
                       manage.WRITE: _("Make and open games"),
                       member.PLAY: _("Play games")},
)
