"""Settings for the payments package's tests: payments on the core packages."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container", "siliconie.authority",
                  "siliconie.payments"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
