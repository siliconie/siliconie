"""Settings for the routing package's tests: routing with the crew (roster) and assets it plans with."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container",
                  "siliconie.geo", "siliconie.assets", "siliconie.roster", "siliconie.routing"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
