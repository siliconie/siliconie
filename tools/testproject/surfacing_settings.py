"""Settings for the surfacing package's tests: surfacing on engagement, with inventory's items and subscriptions'
plans to list."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container",
                  "siliconie.authority", "siliconie.storage", "siliconie.local_disk", "siliconie.notifications",
                  "siliconie.inventory", "siliconie.engagement", "siliconie.geo", "siliconie.form",
                  "siliconie.payments", "siliconie.paylink", "siliconie.subscriptions", "siliconie.surfacing"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
