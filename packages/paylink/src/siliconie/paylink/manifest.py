"""PayLink's manifest: payment links a place shares, paid from a public page."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Manifest, Role, Settings, Text

from . import __version__
from .application import paying
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("paylink", [
    Text("public_url", default="", scope=CONTAINER, max_length=300, permission=manage.MANAGE_PERMISSION,
         label="The address of the public payment page, before a link's slug, such as https://pay.example.com/pay"),
])

manifest = Manifest(
    name="paylink",
    summary="Payment links a place shares, so anyone can pay it from a public page, once or many times.",
    tier="supporting",
    categories=["payments", "payments.mobile_money", "commerce.billing"],
    tags=["public", "links", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    listeners=paying.LISTENERS,
    permissions=[*manage.PERMISSIONS, public.PAY],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.READ: _("See the place's payment links and what was paid through them"),
        manage.MANAGE_PERMISSION: _("Make, change and pause the place's payment links"),
        public.PAY: _("Pay through a payment link"),
    },
)
