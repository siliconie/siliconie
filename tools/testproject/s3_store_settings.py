"""Settings for the s3_store package's tests: storage and the provider, on the core packages."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container", "siliconie.authority",
                  "siliconie.storage", "siliconie.s3_store"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
