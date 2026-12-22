"""Wallet's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Number, PersonalData, Role, Settings

from . import __version__
from .application import personal, wallets
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.provider import WalletProvider
from .infrastructure.store import DjangoStore
from .interface import member, platform
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("wallet", [
    Number("most_balance", default=5000000, minimum=0, maximum=10**12, scope=CONTAINER, permission=platform.FREEZE,
           label="The most one wallet may hold, in its currency, counting top-ups on their way; 0: no limit"),
    Number("most_send", default=1000000, minimum=0, maximum=10**12, scope=CONTAINER, permission=platform.FREEZE,
           label="The most a person may send to another person, or withdraw to a phone, at once; 0: no limit"),
])

manifest = Manifest(
    name="wallet",
    summary="Money a person keeps on the platform: topped up by phone, spent, sent to others and withdrawn to a phone.",
    tier="domain",
    categories=["commerce.billing"],
    tags=["wallet", "stored-value", "top-up"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "payments": ">=0.1.11,<0.2"},
    integrations=[Integration("notifications", "siliconie.wallet.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*member.OPERATIONS, *platform.OPERATIONS],
    permissions=[*member.PERMISSIONS, *platform.PERMISSIONS],
    events=EVENTS,
    listeners=wallets.LISTENERS,
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore, WalletProvider],
    roles=[
        Role("member", "member", member.PERMISSIONS, label="Member"),
        Role("super_admin", "platform", platform.PERMISSIONS, label="Super administrator"),
        Role("support", "platform", [platform.READ], label="Support"),
    ],
    personal_data=[PersonalData("wallet.wallets", personal.export, personal.forget,
                                description="The person's wallets, what moved them and their top-ups. Wallets hold "
                                            "money, so they are frozen when the account closes, never erased.")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.USE: _("Keep money in a wallet, pay with it, send it to others and withdraw it"),
        platform.READ: _("See people's wallets"),
        platform.FREEZE: _("Freeze wallets, and set how much one may hold"),
    },
)
