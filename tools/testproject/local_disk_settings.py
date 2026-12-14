"""Settings for the local_disk package's tests: storage and the provider, on the core packages."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container", "siliconie.authority",
                  "siliconie.storage", "siliconie.local_disk"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
