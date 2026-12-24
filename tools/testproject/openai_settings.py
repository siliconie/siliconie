"""Settings for the openai package's tests."""
from .ai_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.openai"]  # noqa: F405
