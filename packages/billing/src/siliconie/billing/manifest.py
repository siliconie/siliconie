"""Billing's manifest: invoices a place issues, their schedules in instalments, the payments made against them, and
reminders before and after each instalment is due."""
from zoneinfo import available_timezones

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Choice, Manifest, Number, PersonalData, Role, Settings, Text

from . import __version__
from .application import paying, personal
from .application.events import ALL as EVENTS
from .application.ports import Store
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, public, received
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("billing", [
    Text("number_prefix", default="INV", max_length=10, scope=CONTAINER, permission=manage.ISSUE,
         label="What invoice numbers start with, such as INV for INV-2026-0001"),
    Number("remind_days", default=3, minimum=0, maximum=30, scope=CONTAINER, permission=manage.ISSUE,
           label="Days before an instalment is due to remind the customer (0: no reminder)"),
    Choice("time_zone", default="Africa/Dar_es_Salaam", choices=lambda: sorted(available_timezones()), scope=CONTAINER,
           permission=manage.ISSUE, label="The place's time zone: what day it is for due dates and reminders"),
])

manifest = Manifest(
    name="billing",
    summary="Invoices a place issues: lines and taxes, instalment schedules, payments, reminders, paying online.",
    tier="supporting",
    categories=["commerce.billing", "payments"],
    tags=["invoices", "instalments", "receivables", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1.8,<0.2", "paylink": ">=0.1.7,<0.2", "notifications": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *received.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    events=EVENTS,
    listeners=[*paying.LISTENERS, *notices.LISTENERS],
    permissions=[*manage.PERMISSIONS, *received.PERMISSIONS, *member.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", [*manage.PERMISSIONS, *received.PERMISSIONS], label="Owner"),
        Role("manager", "manage", [manage.READ, received.READ], label="Manager"),
        Role("accountant", "manage", [*manage.PERMISSIONS, *received.PERMISSIONS], label="Accountant"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("billing.invoices", personal.export, personal.erase,
                                description="Invoices issued to the person and payments they made or reported")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's invoices, their payments and what it is owed"),
        manage.ISSUE: _("Draft, issue and void the place's invoices"),
        manage.PAYMENTS: _("Record, confirm and cancel payments on the place's invoices"),
        received.READ: _("See invoices other places sent this one"),
        received.PAY: _("Pay invoices other places sent this one"),
        member.MINE: _("See invoices issued to you and tell a place you paid one"),
        public.LOOK: _("See and pay an invoice from its link"),
    },
)
