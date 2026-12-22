"""Settings for the cases package's tests: cases with notifications and thread, and contacts as what they are
about."""
from .thread_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.contacts", "siliconie.cases"]  # noqa: F405
