"""Settings for the quizzes package's tests: with questions."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.questions", "siliconie.quizzes"]  # noqa: F405
