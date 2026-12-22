"""Settings for the pipelines package's tests: pipelines with notifications and activities, and contacts as what
cards are about."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.contacts", "siliconie.activities", "siliconie.pipelines"]  # noqa: F405
