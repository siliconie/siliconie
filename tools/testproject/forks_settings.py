"""Settings for the forks package's tests: forks beside proposals and what that works with."""
from .proposals_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.forks"]  # noqa: F405
