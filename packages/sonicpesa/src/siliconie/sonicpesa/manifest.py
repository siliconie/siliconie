"""SonicPesa's manifest: SonicPesa as one payment provider among others, for a place with a SonicPesa business."""
from siliconie.kernel import CONTAINER, Manifest, SecretRef, Settings, Text

from . import __version__
from .domain import rules
from .infrastructure.provider import SonicPesa

settings = Settings("sonicpesa", [
    Text("business", default="", scope=CONTAINER, max_length=60,
         label="The SonicPesa Business ID, from the Developers page of the SonicPesa app"),
    SecretRef("api_key", default="secret://sonicpesa/api_key", scope=CONTAINER,
              label="The secret holding the SonicPesa API key (sk_live_..., or sk_test_... to try it)"),
    Text("base_url", default=rules.LIVE, scope=CONTAINER, max_length=200,
         label="SonicPesa's gateway API address"),
])

manifest = Manifest(
    name="sonicpesa",
    summary="Takes mobile money, pays out and refunds through SonicPesa, which routes to its own providers.",
    tier="integration",
    categories=["payments.mobile_money", "payments.payouts"],
    tags=["tz", "webhooks", "rest", "aggregator"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://sonicpesa.com/docs"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1.5,<0.2"},
    settings=settings,
    plugins=[SonicPesa],
)
