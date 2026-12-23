"""The gateway's manifest: outside systems take payments through a place."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, PLATFORM, Audience, Bool, Manifest, Number, Role, SecretRef, Settings, Text

from . import __version__
from .application import clients, deliveries
from .application.ports import Sender, Store
from .infrastructure.store import DjangoStore, UrllibSender
from .interface import client, manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("gateway", [
    Text("callback_url", default="", scope=CONTAINER, max_length=500, permission=manage.MANAGE_PERMISSION,
         label="Where callbacks about clients' payments are POSTed: an https address of your system."),
    Text("test_callback_url", default="", scope=CONTAINER, max_length=500, permission=manage.MANAGE_PERMISSION,
         label="Where callbacks about test payments go. Empty: the same address, with \"test\": true in them."),
    SecretRef("signing_secret", default="secret://gateway/signing_secret", scope=CONTAINER,
              permission=manage.MANAGE_PERMISSION,
              label="The secret callbacks are signed with (header X-Siliconie-Signature), shared with your system."),
    Number("timeout", default=10, scope=PLATFORM, minimum=1, maximum=30,
           label="How many seconds a client has to answer a callback."),
    Bool("allow_http", default=False, scope=PLATFORM,
         label="Allow callback addresses without https. Only for development."),
])

manifest = Manifest(
    name="gateway",
    summary="Outside systems take payments through a place, with API keys, and hear back by signed callbacks.",
    tier="supporting",
    categories=["payments", "payments.mobile_money", "payments.payouts"],
    tags=["webhooks", "rest", "api"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "service": ">=0.1,<0.2",
              "container": ">=0.1.1,<0.2",
              "payments": ">=0.1.17,<0.2"},
    audiences=[Audience("gateway", "Payment gateway", CONTAINER,
                        "Outside systems that take, send and give back money through a place, with API keys.")],
    commands=[*client.OPERATIONS, *manage.OPERATIONS],
    listeners=deliveries.LISTENERS,
    permissions=[*client.PERMISSIONS, *manage.PERMISSIONS, manage.SEND],
    settings=settings,
    contracts=[Store, Sender],
    plugins=[DjangoStore, UrllibSender, *clients.PLUGINS],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        client.READ: _("See its own gateway transactions"),
        client.COLLECT: _("Ask people to pay, through the gateway"),
        client.PAY_OUT: _("Send money, through the gateway"),
        client.REFUND: _("Give money back, through the gateway"),
        manage.READ: _("See every client's gateway transactions and callbacks"),
        manage.MANAGE_PERMISSION: _("Set the gateway's callback address and secret, and resend callbacks"),
    },
)
