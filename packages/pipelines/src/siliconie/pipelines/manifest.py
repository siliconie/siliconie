"""Pipelines' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .domain.entities import CARD
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="pipelines",
    summary="Boards of stages that cards move through, with amounts and odds: sales deals, leads, hiring.",
    tier="supporting",
    categories=["customers.crm", "work.workflow"],
    tags=["pipeline", "deals", "leads", "kanban", "forecast"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.pipelines.infrastructure.notices", ">=0.1,<0.2"),
        Integration("activities", "siliconie.pipelines.infrastructure.activities", ">=0.1,<0.2",
                    implements={CARD: ["activities.subject"]}),
    ],
    types=[TypeSpec(CARD, summary="Something moving through a pipeline, such as a deal or a lead")],
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
    ],
    personal_data=[PersonalData("pipelines.cards", personal.export, personal.erase,
                                description="Cards the person made or looks after, and the moves they made")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's pipelines and cards"),
                       manage.WRITE: _("Add and move cards"),
                       manage.CONFIGURE: _("Set up pipelines and their stages")},
)
