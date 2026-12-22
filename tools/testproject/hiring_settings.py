"""Settings for the hiring package's tests: with positions, employment (hiring takes people on) and scoring."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.scoring",  # noqa: F405
                  "siliconie.hiring"]
