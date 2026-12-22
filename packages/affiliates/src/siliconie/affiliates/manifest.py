"""Affiliates' manifest: people who send buyers to a place and earn part of what they pay."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Wallets
from .infrastructure import places
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="affiliates",
    summary="Affiliate programs: people share a code and earn on what their buyers pay, or on fees of businesses they bring.",
    tier="domain",
    categories=["customers.marketing", "commerce.orders"],
    tags=["affiliates", "referrals", "commissions", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store, Wallets],
    plugins=[DjangoStore],
    listeners=places.LISTENERS,
    integrations=[Integration("commerce", "siliconie.affiliates.infrastructure.selling", ">=0.1.7,<0.2"),
                  Integration("payments", "siliconie.affiliates.infrastructure.paying", ">=0.1.12,<0.2"),
                  Integration("wallet", "siliconie.affiliates.infrastructure.wallets", ">=0.1.2,<0.2")],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("super_admin", "platform", manage.PERMISSIONS, label="Super administrator"),
    ],
    personal_data=[PersonalData("affiliates.records", personal.export, personal.erase,
                                description="Programs the person joined, what they earned, and codes they came "
                                            "through as a buyer")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.MANAGE_AFFILIATES: _("Run the place's affiliate program and pay its affiliates"),
                       member.TAKE_PART: _("Join affiliate programs and say which code brought you"),
                       public.LOOK: _("Count affiliate links and read programs"),
                       jobs.MATURE: _("Let commissions be paid once they waited out returns")},
)
