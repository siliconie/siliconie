"""Courses' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings

from . import __version__
from .application.events import EVENTS
from .application.ports import Quizzes, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("courses", [
    Number("lesson_xp", default=5, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=1000,
           label="XP for each lesson done, where achievements is installed"),
    Number("course_xp", default=50, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=10000,
           label="XP for finishing a course"),
])

manifest = Manifest(
    name="courses",
    summary="Self-paced courses of units and lessons, with quiz lessons, progress and completion.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["courses", "lessons", "e-learning", "self-paced", "progress", "completion", "school"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.courses.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("quizzes", "siliconie.courses.infrastructure.quizzing", ">=0.1,<0.2"),
                  Integration("achievements", "siliconie.courses.infrastructure.rewarding", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, Quizzes],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("author", "manage", manage.PERMISSIONS, label="Course writer"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See courses and learners' progress"),
                       manage.WRITE: _("Build and publish courses"),
                       member.LEARN: _("Take courses")},
)
