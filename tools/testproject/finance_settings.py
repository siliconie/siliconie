"""Settings for the finance package's tests: finance on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.finance"]  # noqa: F405
