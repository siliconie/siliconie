"""Settings for the prescribing package's tests: with notifications, storage, inventory, patients and visits."""
from .visits_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.storage", "siliconie.local_disk", "siliconie.inventory",  # noqa: F405
                  "siliconie.prescribing"]
