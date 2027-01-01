"""Marking's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, Role, Settings

from . import __version__
from .application.ports import Allowance, Destination, Marker, Opener, Reader, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("marking", [
    Number("sure_enough", default=90, scope=CONTAINER, permission=manage.OVERSEE, minimum=50, maximum=100,
           label="How sure a reader must be (percent) before a mark skips review"),
])

manifest = Manifest(
    name="marking",
    summary="Paper exams marked question by question, by hand or by a reader, with anything doubtful reviewed first.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["marking", "exams", "scripts", "ocr", "review", "schools"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("gradebook", "siliconie.marking.infrastructure.grading", ">=0.1,<0.2"),
                  Integration("storage", "siliconie.marking.infrastructure.files", ">=0.1,<0.2"),
                  Integration("ai", "siliconie.marking.infrastructure.reading", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *jobs.INTERNAL],
    contracts=[Store, Reader, Marker, Opener, Allowance, Destination],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("examiner", "manage", [manage.MARK], label="Examiner"),
        Role("marking_overseer", "manage", [manage.OVERSEE], label="Oversees marking"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.MARK: _("Mark one's own exams"),
                       manage.OVERSEE: _("See how much marking was done")},
)
