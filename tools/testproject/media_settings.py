"""Settings for the media package's tests: on storage and local disk."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container",
                  "siliconie.authority", "siliconie.storage", "siliconie.local_disk", "siliconie.media"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
