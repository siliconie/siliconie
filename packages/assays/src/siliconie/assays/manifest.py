"""Assays' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role

from . import __version__
from .application.events import EVENTS
from .application.ports import Store, Subject
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="assays",
    summary="What samples were found to hold, said honestly as declared or a lab's report, checked by someone else.",
    tier="supporting",
    categories=["sectors.agriculture"],
    tags=["assays", "lab-results", "grades", "quality", "minerals", "testing"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("lots", "siliconie.assays.infrastructure.lotting", ">=0.1,<0.2"),
                  Integration("notifications", "siliconie.assays.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("assayer", "manage", [manage.READ, manage.WRITE], label="Records assays"),
        Role("assay_checker", "manage", [manage.READ, manage.CHECK], label="Checks assays"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See assays"),
                       manage.WRITE: _("Record and withdraw assays"),
                       manage.CHECK: _("Check others' assays")},
)
