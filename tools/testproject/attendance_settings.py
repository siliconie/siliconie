"""Settings for the attendance package's tests: with employment (managers decide), roster (shifts) and leave."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.approvals",  # noqa: F405
                  "siliconie.leave", "siliconie.roster", "siliconie.attendance"]
