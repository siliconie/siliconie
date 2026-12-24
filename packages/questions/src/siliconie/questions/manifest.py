"""Questions' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.ports import Store, Uses
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="questions",
    summary="A place's question bank of eight kinds, pools to draw from, and marking answers, for any package.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["questions", "question-bank", "quiz", "exam", "assessment", "pool", "marking"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    contracts=[Store, Uses],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("author", "manage", manage.PERMISSIONS, label="Question writer"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the question bank"),
                       manage.WRITE: _("Write questions and pools")},
)
