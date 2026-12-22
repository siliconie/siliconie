"""Settings for the training package's tests: with employment (managers decide), credentials and skills."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.storage",  # noqa: F405
                  "siliconie.credentials", "siliconie.skills", "siliconie.training"]
