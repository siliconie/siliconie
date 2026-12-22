"""Spacemail's manifest: one notifications provider, the mailbox it sends from and the secret it reads."""
from siliconie.kernel import CONTAINER, Choice, Manifest, Number, SecretRef, Settings, Text

from . import __version__
from .domain.rules import HOST, PORT, SSL, STARTTLS
from .infrastructure.smtp import Spacemail

settings = Settings("spacemail", [
    Text("mailbox", default="", scope=CONTAINER, max_length=200,
         label="The Spacemail mailbox to send from (it signs in to the mail server), such as hello@bakery.co.tz"),
    Text("from_name", default="", scope=CONTAINER, max_length=100,
         label="The name people see the email come from, such as Amina Bakery; empty: the address alone"),
    SecretRef("password", default="secret://spacemail/password", scope=CONTAINER,
              label="The mailbox's password"),
    Text("host", default=HOST, scope=CONTAINER, max_length=200, label="Spacemail's mail server"),
    Number("port", default=PORT, scope=CONTAINER, minimum=1, maximum=65535, label="The mail server's port"),
    Choice("security", default=SSL, scope=CONTAINER, choices=(SSL, STARTTLS),
           label="ssl for port 465, starttls for port 587"),
])

manifest = Manifest(
    name="spacemail",
    summary="Sends email for notifications and sign-in from a Spacemail mailbox (Spaceship's email hosting).",
    tier="integration",
    categories=["communication.email"],
    tags=["spacemail", "spaceship", "smtp"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "notifications": ">=0.1,<0.2"},
    settings=settings,
    plugins=[Spacemail],
)
