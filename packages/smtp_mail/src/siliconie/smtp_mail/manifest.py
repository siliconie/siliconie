"""SMTP mail's manifest: one notifications provider, and the sender address a place may set."""
from siliconie.kernel import CONTAINER, Manifest, Settings, Text

from . import __version__
from .infrastructure.smtp import SmtpMail

settings = Settings("smtp_mail", [
    Text("from_address", default="", scope=CONTAINER, max_length=200,
         label="Send email from this address, such as Amina Bakery <hello@bakery.co.tz>; empty: the server's"),
])

manifest = Manifest(
    name="smtp_mail",
    summary="Sends email for notifications and sign-in through the mail server set in Django (SMTP).",
    tier="integration",
    categories=["communication.email"],
    tags=["smtp"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "notifications": ">=0.1,<0.2"},
    settings=settings,
    plugins=[SmtpMail],
)
