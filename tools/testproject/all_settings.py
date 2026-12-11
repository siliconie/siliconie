"""Every framework package installed together: for tools that look at the whole framework."""
from .form_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.notifications", "siliconie.firebase_push",
                  "siliconie.smtp_mail", "siliconie.http"]  # noqa: F405
