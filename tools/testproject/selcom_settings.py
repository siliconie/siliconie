"""Settings for the Selcom package's tests: Selcom on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.selcom"]  # noqa: F405
