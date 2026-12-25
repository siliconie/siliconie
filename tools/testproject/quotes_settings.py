"""Settings for the quotes package's tests: quotes on billing (with payments and notifications)."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.quotes"]  # noqa: F405
