"""Settings for the payroll package's tests: with positions, employment and compensation."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.goals",  # noqa: F405
                  "siliconie.appraisals", "siliconie.compensation", "siliconie.payments",
                  "siliconie.payroll"]
