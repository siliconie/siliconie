"""Settings for the appraisals package's tests: with employment (managers review) and goals."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.goals",  # noqa: F405
                  "siliconie.appraisals"]
