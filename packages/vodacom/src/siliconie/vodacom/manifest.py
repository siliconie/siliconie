"""Vodacom M-Pesa's manifest: one payment provider, for M-Pesa in Tanzania, with the account a place may choose."""
from siliconie.kernel import CONTAINER, PLATFORM, Choice, Manifest, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import Vodacom

settings = Settings("vodacom", [
    SecretRef("api_key", default="secret://vodacom/api_key", scope=CONTAINER,
              label="The secret holding the API key from the M-Pesa OpenAPI portal"),
    Text("public_key", default="", scope=CONTAINER, max_length=4000,
         label="Vodacom's public key from the portal, which encrypts the key and sessions"),
    Text("shortcode", default="", scope=CONTAINER, max_length=20,
         label="The service provider code (shortcode) payments are taken into"),
    Text("payout_shortcode", default="", scope=CONTAINER, max_length=20,
         label="The B2C shortcode payouts are paid from. Empty: no payouts"),
    Choice("environment", default=rules.SANDBOX, choices=(rules.SANDBOX, rules.LIVE), scope=CONTAINER,
           label="The OpenAPI's sandbox, or live once Vodacom approves the app"),
    Text("market", default="vodacomTZN", scope=CONTAINER, max_length=40, label="The OpenAPI market"),
    Text("country", default="TZN", scope=CONTAINER, max_length=3, label="The country code M-Pesa expects"),
    Text("origin", default="*", scope=CONTAINER, max_length=200, label="The Origin header the app was set up with"),
    Text("host", default=rules.HOST, scope=CONTAINER, max_length=200, label="The OpenAPI's host"),
    SecretRef("callback_token", default="secret://vodacom/callback_token", scope=PLATFORM,
              label="The secret every callback must carry as ?token= in its address, when it is set"),
])

manifest = Manifest(
    name="vodacom",
    summary="Takes and pays out M-Pesa in Tanzania through Vodacom's M-Pesa OpenAPI.",
    tier="integration",
    categories=["payments.mobile_money", "payments.payouts"],
    tags=["tz", "rest"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://openapiportal.m-pesa.com"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1,<0.2"},
    settings=settings,
    plugins=[Vodacom],
)
