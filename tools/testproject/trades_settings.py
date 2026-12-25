"""Settings for the trades package's tests: trades on billing, with lots and quotes."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.lots", "siliconie.quotes", "siliconie.trades"]  # noqa: F405
