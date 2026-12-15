"""Settings for the schedules package's tests."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container",
                  "siliconie.geo", "siliconie.schedules"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
