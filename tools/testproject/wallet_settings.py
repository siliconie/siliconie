"""Settings for the wallet package's tests: wallet on payments, with billing to pay invoices from it."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.wallet"]  # noqa: F405
