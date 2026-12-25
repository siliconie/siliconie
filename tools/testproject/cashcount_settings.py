"""Settings for the cash count package's tests: with giving, which takes what sheets post, and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.giving", "siliconie.cashcount"]  # noqa: F405
