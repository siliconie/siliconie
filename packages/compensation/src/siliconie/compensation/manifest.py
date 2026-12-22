"""Compensation's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Ratings, Staff, Store
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("compensation", [
    Bool("two_person", default=True, scope=CONTAINER, permission=manage.APPROVE,
         label="Pay changes need a second person to approve them; off, an approver's own proposals apply at once"),
])

manifest = Manifest(
    name="compensation",
    summary="Pay, allowances and bonuses changed with a second pair of eyes, and benefit plans with enrolment.",
    tier="supporting",
    categories=["people.payroll"],
    tags=["salary", "allowances", "bonuses", "benefits", "pay-range"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.compensation.infrastructure.notices", ">=0.1,<0.2"),
        Integration("employment", "siliconie.compensation.infrastructure.employment", ">=0.1,<0.2"),
        Integration("appraisals", "siliconie.compensation.infrastructure.appraisals", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Staff, Ratings],
    plugins=[DjangoStore],
    settings=settings,
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("compensation.pay", personal.export, personal.erase,
                                description="What a person is and was paid, and their benefits and dependants")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See what people are paid"),
                       manage.WRITE: _("Propose pay changes and run benefit plans"),
                       manage.APPROVE: _("Approve pay changes proposed by others"),
                       member.OWN: _("See your own pay and benefits, and propose pay for your team")},
)
