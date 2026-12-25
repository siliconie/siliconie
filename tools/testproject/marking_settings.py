"""Settings for the marking package's tests: with the gradebook (academics, enrolment, notifications) to send marks
to, and ai on storage to read scans."""
from .ai_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.notifications", "siliconie.academics",  # noqa: F405
                  "siliconie.enrolment", "siliconie.gradebook", "siliconie.marking"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
