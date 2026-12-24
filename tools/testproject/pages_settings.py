"""Settings for the pages package's tests: on versions, with media for pictures."""
from .storage_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.local_disk", "siliconie.versions", "siliconie.media",  # noqa: F405
                  "siliconie.templates", "siliconie.pages"]
