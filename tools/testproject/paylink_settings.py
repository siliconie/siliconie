"""Settings for the PayLink package's tests: PayLink on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.paylink"]  # noqa: F405
