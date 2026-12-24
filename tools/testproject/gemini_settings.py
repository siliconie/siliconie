"""Settings for the gemini package's tests."""
from .ai_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.gemini"]  # noqa: F405
