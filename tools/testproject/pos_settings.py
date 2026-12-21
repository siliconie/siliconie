"""Settings for the pos package's tests: pos on credit, finance, payments, inventory and notifications."""
from .credit_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.storage", "siliconie.local_disk", "siliconie.inventory",  # noqa: F405
                  "siliconie.pos"]
