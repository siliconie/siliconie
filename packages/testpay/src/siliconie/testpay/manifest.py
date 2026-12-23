"""Test payments' manifest: one payment provider for development, which moves no money."""
from siliconie.kernel import CONTAINER, Bool, Choice, Manifest, Settings

from . import __version__
from .domain import rules
from .infrastructure.provider import TestPay

settings = Settings("testpay", [
    Bool("enabled", default=True, scope=CONTAINER,
         label="Take test payments here (only while the server runs in development)"),
    Choice("answer", default=rules.NOW, choices=(rules.NOW, rules.LATER), scope=CONTAINER,
           label="Answer at once, or at the first check, about a minute later, as a phone prompt would"),
])

manifest = Manifest(
    name="testpay",
    summary="A payment provider for development: payments settle at once, and no money moves.",
    tier="integration",
    categories=["payments.mobile_money", "payments.payouts"],
    tags=["development"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "payments": ">=0.1.17,<0.2"},
    settings=settings,
    plugins=[TestPay],
)
