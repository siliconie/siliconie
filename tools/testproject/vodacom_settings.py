"""Settings for the Vodacom M-Pesa package's tests: Vodacom M-Pesa on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.vodacom"]  # noqa: F405
