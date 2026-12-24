"""Leagues' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Checkout, Games, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="leagues",
    summary="Competitions for a game or a sport: free or paid entry, matches, standings, places and prizes.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["leagues", "tournaments", "competitions", "standings", "sports", "games", "prizes"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("payments", "siliconie.leagues.infrastructure.paying", ">=0.1.17,<0.2"),
                  Integration("games", "siliconie.leagues.infrastructure.gaming", ">=0.1,<0.2"),
                  Integration("achievements", "siliconie.leagues.infrastructure.rewarding", ">=0.1,<0.2"),
                  Integration("notifications", "siliconie.leagues.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Games, Checkout],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("organiser", "manage", manage.PERMISSIONS, label="League organiser"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See leagues, entrants and matches"),
                       manage.WRITE: _("Run leagues and record matches"),
                       member.TAKE_PART: _("Enter leagues")},
)
