"""Settings for the courses package's tests: with quizzes, achievements and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.questions", "siliconie.quizzes", "siliconie.achievements",  # noqa: F405
                  "siliconie.courses"]
