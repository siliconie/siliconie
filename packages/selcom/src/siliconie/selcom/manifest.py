"""Selcom's manifest: one payment provider, for mobile money in Tanzania, with the account a place may choose."""
from siliconie.kernel import CONTAINER, PLATFORM, Bool, Manifest, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import Selcom

settings = Settings("selcom", [
    Text("vendor", default="", scope=CONTAINER, max_length=60, label="The vendor (till) number Selcom gave"),
    SecretRef("api_key", default="secret://selcom/api_key", scope=CONTAINER,
              label="The secret holding the API key Selcom issued"),
    SecretRef("api_secret", default="secret://selcom/api_secret", scope=CONTAINER,
              label="The secret holding the API secret requests are signed with"),
    Text("base_url", default=rules.LIVE, scope=CONTAINER, max_length=200,
         label="Selcom's API gateway: the live one, or the test address Selcom gives"),
    Bool("payouts", default=False, scope=CONTAINER,
         label="Send payouts through Selcom's wallet cash-in. Off until it is confirmed with Selcom"),
    Text("email_domain", default="example.com", scope=CONTAINER, max_length=100,
         label="The domain of the email made up for a payer, since Selcom keeps one customer per email"),
    Text("webhook_url", default="", scope=PLATFORM, max_length=500,
         label="Where Selcom calls back: https://<your API>/hooks/payments.selcom, with ?token= when one is set"),
    SecretRef("callback_token", default="secret://selcom/callback_token", scope=PLATFORM,
              label="The secret every callback must carry as ?token= in its address, when it is set"),
])

manifest = Manifest(
    name="selcom",
    summary="Takes and pays out mobile money in Tanzania through Selcom: M-Pesa, Airtel, Tigo, Halopesa.",
    tier="integration",
    categories=["payments.mobile_money", "payments.payouts"],
    tags=["tz", "webhooks", "rest"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://developers.selcommobile.com"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1,<0.2"},
    settings=settings,
    plugins=[Selcom],
)
