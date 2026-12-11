"""Settings for the Flutterwave package's tests: Flutterwave on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.flutterwave"]  # noqa: F405
