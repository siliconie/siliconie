"""Achievements' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Json, Manifest, Number, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("achievements", [
    Json("levels", default=[0, 100, 300, 600, 1000, 1500, 2100, 2800, 3600, 4500], scope=CONTAINER,
         permission=manage.WRITE, label="XP needed to reach each level, from level 1"),
    Number("quiz_xp", default=10, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=1000,
           label="XP for a finished quiz with full marks"),
    Text("timezone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.WRITE,
         label="Time zone streak days are counted in"),
    Bool("leaderboard", default=True, scope=CONTAINER, permission=manage.WRITE,
         label="Show members the leaderboard"),
])

manifest = Manifest(
    name="achievements",
    summary="XP, levels, daily streaks and badges, earned from what people do in any package.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["achievements", "badges", "xp", "levels", "streaks", "leaderboard", "gamification"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.achievements.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("quizzes", "siliconie.achievements.infrastructure.quizzing", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See everyone's XP, levels and badges"),
                       manage.WRITE: _("Set badges, and give XP or badges by hand"),
                       member.OWN: _("See your XP, level, streak and badges")},
)
