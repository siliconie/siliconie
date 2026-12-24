"""Settings for the claude package's tests."""
from .ai_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.claude"]  # noqa: F405
