"""Settings for the skills package's tests: skills with positions as a target."""
from .authority_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.skills"]  # noqa: F405
