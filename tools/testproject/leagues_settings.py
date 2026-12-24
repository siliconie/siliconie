"""Settings for the leagues package's tests: with payments, games, achievements and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.payments", "siliconie.questions", "siliconie.games",  # noqa: F405
                  "siliconie.achievements", "siliconie.leagues"]
