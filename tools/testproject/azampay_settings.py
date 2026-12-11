"""Settings for the AzamPay package's tests: AzamPay on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.azampay"]  # noqa: F405
