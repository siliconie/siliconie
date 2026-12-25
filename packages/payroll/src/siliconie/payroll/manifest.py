"""Payroll's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Payouts, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("payroll", [
    Bool("one_person", default=False, scope=CONTAINER, permission=manage.APPROVE,
         label="Whoever prepares a pay run may approve it (for a place run by one person)"),
])

manifest = Manifest(
    name="payroll",
    summary="Pay runs from what people are paid: deductions such as PAYE and NSSF, payslips, approval by another.",
    tier="supporting",
    categories=["people.payroll"],
    tags=["payslips", "paye", "nssf", "salaries"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "employment": ">=0.1,<0.2", "compensation": ">=0.1.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.payroll.infrastructure.notices", ">=0.1,<0.2"),
                  Integration("payments", "siliconie.payroll.infrastructure.paying", ">=0.1.17,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store, Payouts],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.RUN], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("payroll.payslips", personal.export, personal.erase,
                                description="Payslips, and where a person's pay goes")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See pay runs and payslips"),
                       manage.RUN: _("Prepare pay runs and set deductions"),
                       manage.APPROVE: _("Approve pay runs and pay them out"),
                       member.OWN: _("See your own payslips")},
)
