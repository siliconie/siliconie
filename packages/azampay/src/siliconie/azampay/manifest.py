"""AzamPay's manifest: one payment provider, for mobile money in Tanzania, with the account a place may choose."""
from siliconie.kernel import CONTAINER, PLATFORM, Choice, Manifest, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import AzamPay

settings = Settings("azampay", [
    Text("app_name", default="", scope=CONTAINER, max_length=100, label="The app's name in AzamPay's portal"),
    Text("client_id", default="", scope=CONTAINER, max_length=200, label="The app's client id"),
    SecretRef("client_secret", default="secret://azampay/client_secret", scope=CONTAINER,
              label="The secret holding the app's client secret"),
    SecretRef("api_key", default="secret://azampay/api_key", scope=CONTAINER,
              label="The secret holding the API key AzamPay issued at onboarding, if it issued one"),
    Text("auth_url", default=rules.SANDBOX_AUTH, scope=CONTAINER, max_length=200,
         label="AzamPay's authenticator: the sandbox's until AzamPay gives the live one after KYC"),
    Text("checkout_url", default=rules.SANDBOX_CHECKOUT, scope=CONTAINER, max_length=200,
         label="AzamPay's checkout server: the sandbox's until AzamPay gives the live one"),
    Text("disbursement_url", default=rules.SANDBOX_DISBURSEMENT, scope=CONTAINER, max_length=200,
         label="AzamPay's disbursement server, for payouts: the sandbox's until AzamPay gives the live one"),
    Choice("number_format", default=rules.INTERNATIONAL, choices=(rules.INTERNATIONAL, rules.LOCAL),
           scope=CONTAINER, label="How phone numbers are sent: international (255712345678) or local (0712345678)"),
    Text("payout_account", default="", scope=CONTAINER, max_length=40,
         label="The account payouts are paid from. Empty: no payouts"),
    Text("payout_name", default="", scope=CONTAINER, max_length=100,
         label="The name on the account payouts are paid from"),
    Text("payout_bank", default="azampesa", scope=CONTAINER, max_length=30,
         label="The wallet or bank payouts are paid from, as AzamPay names it, such as azampesa"),
    Text("transfer_type", default="internal", scope=CONTAINER, max_length=30,
         label="The transfer type AzamPay's disbursement expects"),
    Text("public_key", default="", scope=PLATFORM, max_length=4000,
         label="AzamPay's public key (PEM) for checking callbacks. Empty: fetched from AzamPay"),
    SecretRef("callback_token", default="secret://azampay/callback_token", scope=PLATFORM,
              label="The secret every callback must carry as ?token= in its address, when it is set"),
    Text("callback_user", default="", scope=PLATFORM, max_length=100,
         label="The user AzamPay sends in its callbacks, when it was given one"),
    SecretRef("callback_password", default="secret://azampay/callback_password", scope=PLATFORM,
              label="The secret holding the password AzamPay sends in its callbacks"),
])

manifest = Manifest(
    name="azampay",
    summary="Takes and pays out mobile money in Tanzania through AzamPay: Airtel, Tigo, Halopesa, Azampesa, M-Pesa.",
    tier="integration",
    categories=["payments.mobile_money", "payments.payouts"],
    tags=["tz", "webhooks", "rest"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://developerdocs.azampay.co.tz"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1,<0.2"},
    settings=settings,
    plugins=[AzamPay],
)
