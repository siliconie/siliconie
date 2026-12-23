"""Settings for the ballots package's tests: with notifications, so voters are told."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.ballots"]  # noqa: F405
