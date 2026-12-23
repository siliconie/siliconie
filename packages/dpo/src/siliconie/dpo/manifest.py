"""DPO's manifest: one payment provider, for cards and mobile money across Africa, with the account a place may
choose."""
from siliconie.kernel import CONTAINER, Bool, Manifest, Number, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import Dpo

settings = Settings("dpo", [
    SecretRef("company_token", default="secret://dpo/company_token", scope=CONTAINER,
              label="The secret holding the company token DPO issued"),
    Text("service_type", default="", scope=CONTAINER, max_length=20,
         label="The service type number DPO gave for these payments"),
    Text("base_url", default=rules.LIVE, scope=CONTAINER, max_length=200, label="DPO's API3G address"),
    Text("pay_url", default=rules.PAY_PAGE, scope=CONTAINER, max_length=200,
         label="DPO's payment page, where card payers pay"),
    Text("currencies", default="TZS", scope=CONTAINER, max_length=100,
         label="The currencies DPO takes here, such as TZS,USD,KES"),
    Bool("mobile", default=False, scope=CONTAINER,
         label="Push mobile money prompts through DPO, in the countries DPO serves. Ask DPO to turn it on first"),
    Text("country", default="TZ", scope=CONTAINER, max_length=2,
         label="The country of a local number given without its country code"),
    Text("redirect_url", default="", scope=CONTAINER, max_length=500,
         label="Where DPO's page sends a payer back to, when the payment does not say"),
    Number("checkout_minutes", default=60, minimum=5, maximum=1440, scope=CONTAINER,
           label="How long DPO's page stays open for a payment"),
])

manifest = Manifest(
    name="dpo",
    summary="Takes cards, and mobile money across Africa, through DPO Pay (3G Direct Pay).",
    tier="integration",
    categories=["payments.cards", "payments.mobile_money"],
    tags=["africa", "webhooks", "xml"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://docs.dpopay.com"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1.5,<0.2"},
    settings=settings,
    plugins=[Dpo],
)
