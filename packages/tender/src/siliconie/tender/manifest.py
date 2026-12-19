"""Tender's manifest: the root wiring that brings its four layers together."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Manifest, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import AWARD, Store
from .infrastructure import notices
from .infrastructure.approving import Awards
from .infrastructure.store import DjangoStore
from .interface import bidding, jobs, manage, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("tender", [
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.WRITE, label="The place's time zone: which day a tender closes on"),
])

manifest = Manifest(
    name="tender",
    summary="Tenders: sealed bids until a deadline, judged before prices show, then ranked, approved and awarded.",
    tier="supporting",
    categories=["compliance.audit", "commerce"],
    tags=["tenders", "bids", "procurement", "sealed-bids", "award"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "storage": ">=0.1.2,<0.2", "notifications": ">=0.1,<0.2", "boq": ">=0.1,<0.2",
              "approvals": ">=0.1,<0.2", "scoring": ">=0.1,<0.2", "credentials": ">=0.1,<0.2"},
    types=[TypeSpec(AWARD, summary="Who should win a tender")],
    implements={AWARD: ["approvals.subject"]},
    commands=[*manage.OPERATIONS, *bidding.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *bidding.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    settings=settings,
    events=EVENTS,
    listeners=notices.LISTENERS,
    contracts=[Store],
    plugins=[DjangoStore, Awards],
    roles=[
        Role("owner", "manage", [*manage.PERMISSIONS, bidding.PLACE], label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE, manage.EVALUATE, bidding.PLACE], label="Manager"),
        Role("everyone", "member", [bidding.MINE], label="Everyone signed in"),
    ],
    personal_data=[PersonalData("tender.bids", personal.export, personal.erase,
                                description="Bids the person made as themself, and questions they asked")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's tenders, and bids once opened"),
                       manage.WRITE: _("Write, publish and run tenders"),
                       manage.EVALUATE: _("Open and judge bids"), manage.AWARD: _("Propose who wins a tender"),
                       bidding.PLACE: _("Bid for the place"), bidding.MINE: _("Bid as themself")},
)
