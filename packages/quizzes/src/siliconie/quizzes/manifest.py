"""Quizzes' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.holds import Holds
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="quizzes",
    summary="Quizzes from the question bank: timed attempts, practice and exams, marking, review and results.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["quiz", "exam", "test", "practice", "survey", "attempt", "marking", "leaderboard"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "questions": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore, Holds],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("author", "manage", manage.PERMISSIONS, label="Quiz writer"),
        Role("marker", "manage", [manage.READ, manage.MARK], label="Marker"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See quizzes, attempts and results"),
                       manage.WRITE: _("Write and open quizzes"),
                       manage.MARK: _("Mark written answers"),
                       member.TAKE: _("Take quizzes")},
)
