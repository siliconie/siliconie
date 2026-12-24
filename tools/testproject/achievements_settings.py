"""Settings for the achievements package's tests: with quizzes and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.questions", "siliconie.quizzes", "siliconie.achievements"]  # noqa: F405
