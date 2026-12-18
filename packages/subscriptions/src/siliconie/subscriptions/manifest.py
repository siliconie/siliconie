"""Subscriptions' manifest: plans a place offers, people's subscriptions and their charges, credit, limits on use,
codes that give a plan, and Pay For Me for a plan."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Manifest, Number, Role, Settings, TypeSpec

from . import __version__
from .application import checkout, pfm
from .application.ports import Store
from .infrastructure import notices
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, platform, public
from .application.events import ALL as EVENTS
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("subscriptions", [
    Number("retry_days", default=3, minimum=1, maximum=30, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
           label="Days between tries to charge a period the subscriber's credit could not cover"),
    Number("max_failures", default=3, minimum=1, maximum=10, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
           label="Failed tries in a row before a subscription is canceled"),
    Bool("ask_to_pay", default=True, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
         label="When a period cannot be charged, ask the subscriber to pay it on the mobile number that paid "
               "before"),
])

manifest = Manifest(
    name="subscriptions",
    summary="Plans a place offers, subscriptions charged each period from credit, usage limits, codes, Pay For Me.",
    tier="supporting",
    categories=["commerce.billing", "payments"],
    tags=["subscriptions", "plans", "recurring", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    types=[TypeSpec("subscriptions.plan", summary="A plan people subscribe to, paid each period")],
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1.5,<0.2", "paylink": ">=0.1.6,<0.2",
              "notifications": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *public.OPERATIONS, *platform.OPERATIONS, *jobs.OPERATIONS],
    events=EVENTS,
    listeners=[*checkout.LISTENERS, *pfm.LISTENERS, *notices.LISTENERS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, public.LOOK, *platform.PERMISSIONS, *jobs.INTERNAL],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("treasurer", "platform", platform.PERMISSIONS, label="Treasurer"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's plans, subscribers and what they bring"),
        manage.MANAGE_PERMISSION: _("Make and change the place's plans and codes, and act on its subscriptions"),
        member.SUBSCRIBE: _("Subscribe to plans, pay for them, and manage your own subscriptions"),
        public.LOOK: _("See public plans"),
        platform.READ: _("See every place's plans, subscribers and what they bring"),
    },
)
