"""Settings for the sharing package's tests: sharing beside versions, whose documents are the first things it shows."""
from .versions_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.sharing"]  # noqa: F405
