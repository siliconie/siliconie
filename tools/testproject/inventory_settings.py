"""Settings for the inventory package's tests: inventory on storage, local disk and notifications."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container",
                  "siliconie.authority", "siliconie.storage", "siliconie.local_disk", "siliconie.notifications",
                  "siliconie.inventory"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
