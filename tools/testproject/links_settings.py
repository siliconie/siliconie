"""Settings for the links package's tests: links beside versions, whose items are the first things it joins."""
from .versions_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.links"]  # noqa: F405
