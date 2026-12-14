"""Settings for the firebase_push package's tests: notifications and the provider, on the core packages."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.container", "siliconie.authority",
                  "siliconie.notifications", "siliconie.firebase_push"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
