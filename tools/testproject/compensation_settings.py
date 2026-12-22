"""Settings for the compensation package's tests: with positions and employment (pay ranges, managers) and
appraisals (last ratings)."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.goals",  # noqa: F405
                  "siliconie.appraisals", "siliconie.compensation"]
