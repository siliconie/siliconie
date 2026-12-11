"""Firebase push's manifest: one notifications provider, and the secret it reads."""
from siliconie.kernel import CONTAINER, Manifest, SecretRef, Settings

from . import __version__
from .infrastructure.fcm import FirebasePush

settings = Settings("firebase_push", [
    SecretRef("service_account", default="secret://firebase_push/service_account", scope=CONTAINER,
              label="Firebase service account (its JSON file) for phone push; a place may use its own"),
])

manifest = Manifest(
    name="firebase_push",
    summary="Sends phone pushes for notifications through Firebase Cloud Messaging, to Android, iOS and web apps.",
    tier="integration",
    categories=["communication.push"],
    tags=["firebase", "fcm"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "notifications": ">=0.1,<0.2"},
    settings=settings,
    plugins=[FirebasePush],
)
