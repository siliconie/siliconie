"""PayLink's manifest: payment links a place shares, paid from a public page, and Pay For Me requests that others pay
together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Manifest, Number, Role, Settings, Text

from . import __version__
from .application import events, forms as pay_questions, paying, pfm as pay_for_me
from .application.ports import Store
from .infrastructure.collector import PayQuestions
from .infrastructure.store import DjangoStore
from .interface import manage, pfm, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("paylink", [
    Text("public_url", default="", scope=CONTAINER, max_length=300, permission=manage.MANAGE_PERMISSION,
         label="The address of the public payment page, before a link's slug, such as https://pay.example.com/pay"),
    Text("pfm_public_url", default="", scope=CONTAINER, max_length=300, permission=manage.MANAGE_PERMISSION,
         label="The address of the Pay For Me page, before a request's slug, such as https://pay.example.com/pfm"),
    Bool("pfm_enabled", default=False, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
         label="Accept Pay For Me: people may ask others to pay this place's links for them. Turning it off stops "
               "new requests; open ones keep running"),
    Bool("pfm_guests", default=True, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
         label="Guests can pay: anyone with a request's address may contribute without signing in"),
    Bool("pfm_requester_limits", default=False, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
         label="Requesters may set stricter limits on their own request, never looser ones"),
    Bool("pfm_over_target", default=False, scope=CONTAINER, permission=manage.MANAGE_PERMISSION,
         label="Allow overpaying: a contribution may be more than is still needed; the place keeps the extra"),
    Number("pfm_expiry_hours", default=72, minimum=1, maximum=8760, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="How long a request stays open unless its requester says"),
    Number("pfm_max_expiry_hours", default=168, minimum=1, maximum=8760, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="The longest a request may stay open"),
    Text("pfm_min_contribution", default="1000", scope=CONTAINER, max_length=20,
         permission=manage.MANAGE_PERMISSION,
         label="The least one contribution may be, such as 1000; less only when less is still needed"),
    Number("pfm_max_contributors", default=0, minimum=0, maximum=100000, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="Contributors per request. 0: no limit"),
    Number("pfm_open_per_person", default=3, minimum=1, maximum=1000, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="Open requests one person may have here"),
    Number("pfm_hold_minutes", default=10, minimum=1, maximum=1440, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION,
           label="How long a started contribution reserves its part of the goal while its payment is awaited"),
    Number("pfm_share_depth", default=1, minimum=0, maximum=5, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION,
           label="Levels of shares allowed below a request. 0 turns shares off"),
    Number("pfm_shares_per_request", default=5, minimum=0, maximum=100, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="How many shares one request may have"),
    Number("pfm_share_close_minutes", default=60, minimum=0, maximum=10080, scope=CONTAINER,
           permission=manage.MANAGE_PERMISSION, label="A share must close this long before the request it shares"),
])

manifest = Manifest(
    name="paylink",
    summary="Public payment links, Pay For Me requests that people pay together, and forms' pay questions.",
    tier="supporting",
    categories=["payments", "payments.mobile_money", "commerce.billing"],
    tags=["public", "links", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "payments": ">=0.1.5,<0.2", "form": ">=0.1.5,<0.2"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS, *pfm.OPERATIONS],
    events=events.ALL,
    listeners=[*paying.LISTENERS, *pay_for_me.LISTENERS, *pay_questions.LISTENERS],
    permissions=[*manage.PERMISSIONS, public.PAY, *pfm.PERMISSIONS, *pfm.INTERNAL],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore, PayQuestions],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
        Role("everyone", "member", pfm.PERMISSIONS, label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's payment links and what was paid through them"),
        manage.MANAGE_PERMISSION: _("Make, change and pause the place's payment links"),
        public.PAY: _("Pay through a payment link, or towards a Pay For Me request"),
        pfm.ASK: _("Ask others to pay a payment link for you, share someone's request, and contribute"),
    },
)
