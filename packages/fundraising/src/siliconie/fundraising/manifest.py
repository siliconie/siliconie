"""Fundraising's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Checkout, Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="fundraising",
    summary="Fundraising campaigns with a goal, gifts online or by hand, a donor wall, updates and milestones.",
    tier="supporting",
    categories=["payments"],
    tags=["fundraising", "donations", "crowdfunding", "charity"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("payments", "siliconie.fundraising.infrastructure.paying", ">=0.1.17,<0.2"),
        Integration("notifications", "siliconie.fundraising.infrastructure.notices", ">=0.1,<0.2"),
    ],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Checkout],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("fundraising.mine", personal.export, personal.erase,
                                description="Gifts someone gave and what they wrote on the donor wall")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's campaigns and every gift"),
                       manage.WRITE: _("Run campaigns and record gifts"),
                       member.GIVE: _("Give to campaigns")},
)
