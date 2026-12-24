"""Settings for the games package's tests: with questions and achievements."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.questions", "siliconie.achievements", "siliconie.games"]  # noqa: F405
