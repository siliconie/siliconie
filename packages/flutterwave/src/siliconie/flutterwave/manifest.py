"""Flutterwave's manifest: one payment provider, for mobile money and cards, with the account a place may
choose."""
from siliconie.kernel import CONTAINER, PLATFORM, Bool, Manifest, Number, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import Flutterwave

settings = Settings("flutterwave", [
    Text("client_id", default="", scope=CONTAINER, max_length=200, label="The v4 API client id"),
    SecretRef("client_secret", default="secret://flutterwave/client_secret", scope=CONTAINER,
              label="The secret holding the v4 API client secret"),
    Text("base_url", default=rules.SANDBOX, scope=CONTAINER, max_length=200,
         label="Flutterwave's API: the sandbox until you set the live address from your dashboard"),
    Text("token_url", default=rules.TOKEN_URL, scope=CONTAINER, max_length=300,
         label="Where client-credentials tokens are issued"),
    Text("currencies", default="TZS", scope=CONTAINER, max_length=100,
         label="The currencies taken through Flutterwave, separated by commas, such as TZS,KES"),
    Bool("payouts", default=False, scope=CONTAINER,
         label="Send payouts through Flutterwave's direct transfers. Off until it is confirmed with Flutterwave"),
    Text("email_domain", default="example.com", scope=CONTAINER, max_length=100,
         label="The domain of the email made up for a payer, since Flutterwave keeps one customer per email"),
    Text("redirect_url", default="", scope=CONTAINER, max_length=500,
         label="Where a payer returns after a step Flutterwave shows them, if any"),
    Bool("cards", default=False, scope=CONTAINER,
         label="Take cards on Flutterwave's hosted checkout page, with the secret key below"),
    SecretRef("secret_key", default="secret://flutterwave/secret_key", scope=CONTAINER,
              label="The secret holding the account's secret key (FLWSECK-…), which the hosted checkout takes"),
    Text("standard_url", default=rules.STANDARD, scope=CONTAINER, max_length=200,
         label="The API the hosted checkout lives on"),
    Number("checkout_minutes", default=60, minimum=5, maximum=1440, scope=CONTAINER,
           label="How long Flutterwave's card page stays open for a payment"),
    SecretRef("webhook_secret", default="secret://flutterwave/webhook_secret", scope=PLATFORM,
              label="The secret hash set in Flutterwave's dashboard, which signs its webhooks"),
])

manifest = Manifest(
    name="flutterwave",
    summary="Takes mobile money and cards, and pays out mobile money, through Flutterwave, in Tanzania and beyond.",
    tier="integration",
    categories=["payments.mobile_money", "payments.cards", "payments.payouts"],
    tags=["tz", "africa", "webhooks", "rest"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://developer.flutterwave.com"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1.6,<0.2"},
    settings=settings,
    plugins=[Flutterwave],
)
