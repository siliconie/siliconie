"""Settings for the credit package's tests: credit on finance, payments and notifications."""
from .finance_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.notifications", "siliconie.credit"]  # noqa: F405
