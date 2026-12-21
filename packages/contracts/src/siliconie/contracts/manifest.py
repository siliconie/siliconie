"""Contracts' manifest: the root wiring that brings its four layers together."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Integration, Manifest, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import CERTIFICATE, CHANGE, CONTRACT, Billing, Store
from .infrastructure import notices
from .infrastructure.approving import Certificates, Changes, Contracts
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, working
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("contracts", [
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.WRITE, label="The place's time zone: which day work ends and payments are due"),
])

manifest = Manifest(
    name="contracts",
    summary="Contracts for work: terms, agreed changes, payment certificates from measured work, and what was paid.",
    tier="supporting",
    categories=["commerce", "compliance.audit"],
    tags=["contracts", "certificates", "retention", "variations", "construction"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "storage": ">=0.1.2,<0.2", "notifications": ">=0.1,<0.2", "boq": ">=0.1,<0.2",
              "approvals": ">=0.1,<0.2"},
    types=[TypeSpec(CONTRACT, summary="Work agreed with a contractor"),
           TypeSpec(CHANGE, summary="A change to a contract"),
           TypeSpec(CERTIFICATE, summary="What is due for work done")],
    implements={t: ["approvals.subject"] for t in (CONTRACT, CHANGE, CERTIFICATE)},
    commands=[*manage.OPERATIONS, *working.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *working.PERMISSIONS, *jobs.INTERNAL],
    settings=settings,
    events=EVENTS,
    listeners=notices.LISTENERS,
    contracts=[Store, Billing],
    plugins=[DjangoStore, Contracts, Changes, Certificates],
    integrations=[Integration("billing", "siliconie.contracts.infrastructure.billed", ">=0.1.9,<0.2")],
    roles=[
        Role("owner", "manage", [*manage.PERMISSIONS, working.PLACE], label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE, manage.VALUE, working.PLACE], label="Manager"),
        Role("accountant", "manage", [manage.READ, manage.PAY], label="Accountant"),
        Role("everyone", "member", [working.MINE], label="Everyone signed in"),
    ],
    personal_data=[PersonalData("contracts.contracts", personal.export, personal.erase,
                                description="Contracts the person works under as themself, and what was paid")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's contracts"),
                       manage.WRITE: _("Write contracts and propose changes"),
                       manage.VALUE: _("Value work done"),
                       manage.CERTIFY: _("Certify payments, completion and termination"),
                       manage.PAY: _("Pay certificates and record payments"),
                       working.PLACE: _("Work under contracts for the place"),
                       working.MINE: _("Work under contracts as themself")},
)
