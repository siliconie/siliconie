"""Settings for the leave package's tests: leave with employment (managers decide), approvals and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.approvals",  # noqa: F405
                  "siliconie.leave"]
