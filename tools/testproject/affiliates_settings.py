"""Settings for the affiliates package's tests: commissions from commerce's orders."""
from .commerce_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.affiliates"]  # noqa: F405
