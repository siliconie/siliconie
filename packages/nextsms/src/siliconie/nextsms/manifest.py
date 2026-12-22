"""NEXT SMS's manifest: one notifications provider, the sender name it sends from and the secrets it reads."""
from siliconie.kernel import CONTAINER, PLATFORM, Bool, Manifest, SecretRef, Settings, Text

from . import __version__
from .infrastructure.client import NextSms

settings = Settings("nextsms", [
    Text("sender_id", default="", scope=CONTAINER, max_length=11,
         label="The sender name messages come from, as NEXT SMS approved it, such as SonicPesa"),
    SecretRef("api_token", default="secret://nextsms/api_token", scope=CONTAINER,
              label="The API token from NEXT SMS (Customer Profile, API Keys)"),
    SecretRef("login", default="secret://nextsms/login", scope=CONTAINER,
              label="For older accounts without a token: username:password, sent the old way (API v1)"),
    SecretRef("verify_token", default="secret://nextsms/verify_token", scope=PLATFORM,
              label="The Verify Token set with the delivery report address in NEXT SMS"),
    Bool("test_mode", default=False, scope=CONTAINER,
         label="Send to NEXT SMS's test address: nothing is sent and nothing is charged"),
])

manifest = Manifest(
    name="nextsms",
    summary="Sends text messages for notifications and sign-in through NEXT SMS (messaging-service.co.tz).",
    tier="integration",
    categories=["communication.sms"],
    tags=["nextsms", "tanzania"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "notifications": ">=0.1,<0.2"},
    settings=settings,
    plugins=[NextSms],
)
