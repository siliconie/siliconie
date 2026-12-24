"""Settings for the templates package's tests."""
from .storage_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.templates"]  # noqa: F405
